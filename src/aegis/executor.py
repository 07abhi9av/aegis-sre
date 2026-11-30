"""Opt-in local lab executor; never loaded with credentials by the HTTP service."""

import json
import subprocess
import time
from pathlib import Path

from aegis.collector import CollectionError, KubectlCollector
from aegis.engine import investigate
from aegis.models import Plan, now
from aegis.planner import PolicyError, make_plan
from aegis.store import Store


class PatchRejected(ValueError):
    pass


class LabExecutor:
    def __init__(self, reader_config: Path, executor_config: Path):
        self.reader = KubectlCollector(reader_config)
        self.writer = KubectlCollector(executor_config)

    def patch(self, p: Plan, dry_run: bool):
        args = self.writer.prefix + [
            "-n",
            "aegis-demo",
            "patch",
            "deployment",
            p.deployment,
            "--type=json",
            "-p",
            json.dumps(p.patch),
            "-o",
            "json",
        ]
        if dry_run:
            args.append("--dry-run=server")
        try:
            subprocess.run(args, capture_output=True, timeout=10, check=True)  # noqa: S603 -- fixed patch verb and server-stored deterministic plan
        except subprocess.CalledProcessError as exc:
            raise PatchRejected("API server rejected the preconditioned patch") from exc

    def execute(self, store: Store, ident: str, token: str, timeout: float = 90) -> dict:
        p, original = store.bundle(ident)
        if p.source != "live" or p.namespace != "aegis-demo" or p.deployment != "payment-api":
            raise PolicyError("Executor is restricted to the live disposable payment-api lab")
        # Rebuild the only allowed operation; never execute an arbitrary persisted patch.
        expected = make_plan(original, p.baseline, at=p.created_at)
        if expected.patch != p.patch or p.after_image != p.baseline.image:
            raise PolicyError("Stored patch does not match deterministic policy")
        current = self.reader.collect(p.deployment)
        writer_view = self.writer.collect(p.deployment)
        if current.model_dump(exclude={"collected_at"}) != writer_view.model_dump(
            exclude={"collected_at"}
        ):
            raise PolicyError("Reader and executor do not observe the same target")
        store.claim_execution(ident, token, current)
        started = time.monotonic()
        try:
            self.patch(p, dry_run=True)
            if p.expires_at <= now():
                raise PatchRejected("Approval expired before apply")
            self.patch(p, dry_run=False)
        except PatchRejected:
            store.finish_execution(
                ident, "failed", {"reason": "server_rejected_or_expired", "automatic_retry": False}
            )
            return store.execution(ident)
        except (subprocess.SubprocessError, OSError):
            # A timeout can mean the server committed a write and its reply was lost.
            store.finish_execution(
                ident, "uncertain", {"reason": "write_transport_failure", "automatic_retry": False}
            )
            return store.execution(ident)
        store.finish_execution(
            ident, "applied", {"reason": "patch_accepted", "automatic_retry": False}
        )
        last = None
        while time.monotonic() - started < timeout:
            try:
                last = self.reader.collect(p.deployment)
                if last.deployment.uid != p.uid or last.deployment.image != p.after_image:
                    break
                if investigate(last).cause == "healthy":
                    image_ids = {
                        pod.image_id.removeprefix("docker-pullable://") for pod in last.pods
                    }
                    # Some runtimes report only a config ID. Do not call that a verified digest.
                    if image_ids == {p.after_image}:
                        store.finish_execution(
                            ident,
                            "verified",
                            {
                                "reason": "rollout_and_digest_verified",
                                "elapsed_seconds": round(time.monotonic() - started, 3),
                                "snapshot": last.model_dump(mode="json"),
                                "business_health": "not assessed by executor; use independent application checks",
                            },
                        )
                        return store.execution(ident)
            except CollectionError:
                pass
            time.sleep(1)
        store.finish_execution(
            ident,
            "verification_failed",
            {
                "reason": "rollout_digest_or_collection_not_verified",
                "automatic_retry": False,
                "snapshot": last.model_dump(mode="json") if last else None,
            },
        )
        return store.execution(ident)
