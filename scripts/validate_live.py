"""Real disposable-cluster acceptance experiment. Never accepts a non-lab target.

This harness explicitly auto-approves ONLY its synthetic local workload. It measures
automated experiment timings, not human response time or production MTTR.
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

from aegis.collector import CollectionError, KubectlCollector
from aegis.engine import investigate
from aegis.executor import LabExecutor
from aegis.models import now
from aegis.planner import PolicyError, capture_baseline, make_plan
from aegis.report import incident_report
from aegis.store import Store, review_hash

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
ADMIN = ROOT / "lab/generated/admin.kubeconfig"
READER = ROOT / "lab/generated/reader.kubeconfig"
WRITER = ROOT / "lab/generated/executor.kubeconfig"
PREFIX = [
    "kubectl",
    "--kubeconfig",
    str(ADMIN),
    "--context",
    "kind-aegis",
    "-n",
    "aegis-demo",
    "--request-timeout=10s",
]
STORE = Store(ROOT / ".aegis/state.db")
OUT = Path(os.environ.get("AEGIS_LIVE_REPORT_DIR", str(ROOT / "evaluation/live"))).resolve()
OUT.mkdir(parents=True, exist_ok=True)
subprocess.run(  # noqa: S603 -- trusted helper for the explicitly selected disposable lab
    [sys.executable, str(ROOT / "lab/reader_config.py")],
    check=True,
    capture_output=True,
    timeout=30,
)
reader = KubectlCollector(READER)
writer = KubectlCollector(WRITER)


def command(args, prefix=PREFIX, check=True):
    return subprocess.run(prefix + args, capture_output=True, check=check, timeout=30)  # noqa: S603 -- fixed local lab target, internal argument lists


def patch(value):
    command(["patch", "deployment", "payment-api", "--type=strategic", "-p", json.dumps(value)])


def await_cause(expected, timeout=100):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            s = reader.collect("payment-api")
            if investigate(s).cause == expected:
                return s
        except CollectionError:
            pass
        time.sleep(1)
    raise RuntimeError(f"Expected {expected} did not stabilize within {timeout}s")


def save_packet(name, s):
    ident = STORE.add_incident(s)
    (OUT / f"{name}.json").write_text(
        json.dumps(
            {
                "id": ident,
                "snapshot": s.model_dump(mode="json"),
                "diagnosis": investigate(s).model_dump(),
            },
            indent=2,
        )
        + "\n"
    )
    (OUT / f"{name}.md").write_text(incident_report(ident, s))
    return ident


def restore(image):
    # Explicit harness control, not remediation inferred by Aegis.
    patch(
        {
            "spec": {
                "template": {
                    "spec": {
                        "nodeSelector": None,
                        "containers": [
                            {
                                "name": "payment-api",
                                "image": image,
                                "command": ["python", "/app/app.py"],
                            }
                        ],
                    }
                }
            }
        }
    )
    return await_cause("healthy")


def application_probe(client, key, amount=1250):
    response = client.post(
        "/payments", headers={"Idempotency-Key": key}, json={"amount_cents": amount}
    )
    response.raise_for_status()
    return response.status_code, response.json()


def main():
    result = {
        "schema_version": 1,
        "started_at": now().isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "kind": subprocess.check_output([shutil.which("kind"), "version"], text=True).strip(),  # noqa: S603 -- installed official lab tool, fixed version query
            "kubernetes": json.loads(command(["version", "-o", "json"]).stdout)["serverVersion"][
                "gitVersion"
            ],
        },
        "scope": "real local kind cluster; synthetic disposable workload; harness approvals; no human study",
        "checks": {},
        "cases": [],
    }
    healthy = await_cause("healthy")
    baseline = capture_baseline(healthy, "local-lab-harness")
    (ROOT / "lab/generated/baseline.json").write_text(baseline.model_dump_json(indent=2))
    save_packet("healthy-before", healthy)
    reader_prefix = reader.prefix + ["-n", "aegis-demo"]
    forbidden = command(
        [
            "patch",
            "deployment",
            "payment-api",
            "--type=strategic",
            "-p",
            '{"spec":{"replicas":1}}',
            "--dry-run=server",
        ],
        prefix=reader_prefix,
        check=False,
    )
    secret_read = command(["get", "secrets"], prefix=reader_prefix, check=False)
    assert forbidden.returncode != 0 and b"Forbidden" in forbidden.stderr
    assert secret_read.returncode != 0 and b"Forbidden" in secret_read.stderr
    result["checks"].update(reader_patch_denied=True, reader_secret_read_denied=True)
    # Compare packet assembly with the explicit manual telemetry collection runbook.
    t = time.monotonic()
    raw_bytes = 0
    for args in [
        ["get", "deployment", "payment-api", "-o", "json"],
        ["get", "replicasets", "-o", "json"],
        ["get", "pods", "-o", "json"],
        ["get", "events", "-o", "json"],
    ]:
        raw_bytes += len(command(args, prefix=reader_prefix).stdout)
    manual_elapsed = time.monotonic() - t
    t = time.monotonic()
    assembled = reader.collect("payment-api")
    result["collection_comparison"] = {
        "manual_runbook_commands": 4,
        "manual_raw_bytes": raw_bytes,
        "manual_collection_seconds": round(manual_elapsed, 4),
        "aegis_get_commands": 4,
        "aegis_initial_config_inspection_commands": 1,
        "aegis_packet_bytes": len(assembled.model_dump_json().encode()),
        "aegis_collection_seconds_excluding_config_init": round(time.monotonic() - t, 4),
        "interpretation": "Assembly only. Same real lab state; no human diagnosis timing, accuracy comparison, or time-saved claim.",
    }
    with httpx.Client(base_url="http://127.0.0.1:18080", timeout=5, trust_env=False) as client:
        key = "experiment-" + str(time.time_ns())
        code, payment = application_probe(client, key)
        assert code == 201
        assert application_probe(client, key)[1]["payment_id"] == payment["payment_id"]
        conflict = client.post(
            "/payments", headers={"Idempotency-Key": key}, json={"amount_cents": 999}
        )
        assert conflict.status_code == 409
        result["checks"]["idempotency_and_conflict_before"] = True
        # Preserve desired template; mutate only the image for the supported recovery.
        injected = time.monotonic()
        patch(
            {
                "spec": {
                    "template": {
                        "spec": {
                            "containers": [
                                {
                                    "name": "payment-api",
                                    "image": "example.invalid/aegis/payment-api:missing",
                                }
                            ]
                        }
                    }
                }
            }
        )
        failed = await_cause("image_pull")
        save_packet("image-pull", failed)
        result["cases"].append(
            {
                "injection": "nonexistent_image_reference",
                "expected": "image_pull",
                "observed": investigate(failed).cause,
                "injection_to_observed_seconds": round(time.monotonic() - injected, 3),
            }
        )
        p = make_plan(failed, baseline)
        STORE.add_plan(p, failed)
        execution = LabExecutor(READER, WRITER)
        try:
            execution.execute(STORE, p.id, "unapproved")
            raise AssertionError("Unapproved execution unexpectedly succeeded")
        except PolicyError:
            result["checks"]["unapproved_execution_denied"] = True
        export_token = STORE.approve(p.id, review_hash(p), "lab-harness", "export")
        try:
            execution.execute(STORE, p.id, export_token)
            raise AssertionError("Export approval unexpectedly authorized execution")
        except PolicyError:
            result["checks"]["export_token_cannot_execute"] = True
        # Create a second reviewed plan, then cause real metadata/resourceVersion drift.
        failed = await_cause("image_pull")
        stale = make_plan(failed, baseline)
        STORE.add_plan(stale, failed)
        stale_token = STORE.approve(stale.id, review_hash(stale), "lab-harness", "execute")
        patch({"metadata": {"annotations": {"aegis.dev/experiment": str(time.time_ns())}}})
        try:
            execution.execute(STORE, stale.id, stale_token)
            raise AssertionError("Stale evidence unexpectedly authorized execution")
        except PolicyError:
            result["checks"]["real_resource_version_drift_denied"] = True
        for attempt in range(5):
            failed = await_cause("image_pull")
            p = make_plan(failed, baseline)
            STORE.add_plan(p, failed)
            token = STORE.approve(p.id, review_hash(p), "lab-harness", "execute")
            try:
                outcome = execution.execute(STORE, p.id, token)
                break
            except PolicyError:
                # Refusal before claim/write requires a NEW plan/approval, never a write retry.
                if attempt == 4:
                    raise
                time.sleep(1)
        assert outcome["status"] == "verified", outcome
        result["execution"] = outcome
        result["checks"]["approved_live_rollback_verified"] = True
        try:
            execution.execute(STORE, p.id, token)
            raise AssertionError("Consumed execution token unexpectedly reused")
        except PolicyError:
            result["checks"]["execution_replay_denied"] = True
        # Independent application verification after pod/image verification.
        for _ in range(20):
            try:
                code, replay = application_probe(client, key)
                if code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(1)
        assert (
            code == 200
            and replay["payment_id"] == payment["payment_id"]
            and replay["replayed"] is True
        )
        assert (
            client.post(
                "/payments", headers={"Idempotency-Key": key}, json={"amount_cents": 999}
            ).status_code
            == 409
        )
        result["checks"]["persistent_idempotency_and_conflict_after_rollback"] = True
        result["automated_failure_to_verified_application_seconds"] = round(
            time.monotonic() - injected, 3
        )
        save_packet("recovered", await_cause("healthy"))
    # Real negative incident taxonomy; these must NEVER produce a rollback plan.
    faults = [
        (
            "crash-loop",
            "crash_loop",
            {
                "containers": [
                    {"name": "payment-api", "command": ["python", "-c", "raise SystemExit(1)"]}
                ]
            },
        ),
        (
            "oom",
            "oom",
            {
                "containers": [
                    {
                        "name": "payment-api",
                        "command": [
                            "python",
                            "-c",
                            "import time; time.sleep(1); memory=bytearray(256*1024*1024); time.sleep(30)",
                        ],
                    }
                ]
            },
        ),
        (
            "unschedulable",
            "scheduling",
            {"nodeSelector": {"aegis.invalid/placement": "nonexistent"}},
        ),
    ]
    for name, expected, fault in faults:
        restore(baseline.image)
        start = time.monotonic()
        patch({"spec": {"template": {"spec": fault}}})
        s = await_cause(expected)
        save_packet(name, s)
        denied = False
        try:
            make_plan(s, baseline)
        except PolicyError:
            denied = True
        assert denied
        result["cases"].append(
            {
                "injection": name,
                "expected": expected,
                "observed": investigate(s).cause,
                "injection_to_observed_seconds": round(time.monotonic() - start, 3),
                "remediation_denied": denied,
            }
        )
    final = restore(baseline.image)
    save_packet("healthy-final", final)
    result["finished_at"] = now().isoformat()
    result["limitations"] = [
        "One local cluster and one run per fault. Synthetic service and auto-approving experiment harness.",
        "Not an independent holdout, human operator study, production accuracy score, or production MTTR measurement.",
        "Ledger idempotency checks cover this demo invariant only, not financial correctness or compliance.",
        "No live LLM quality or AI-versus-human claim. No paid cloud.",
    ]
    (OUT / "latest.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                "result": "passed",
                "checks": result["checks"],
                "cases": result["cases"],
                "report": str(OUT / "latest.json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
