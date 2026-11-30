import argparse
import json
import os
import sys
from pathlib import Path

from pydantic import ValidationError

from aegis.collector import CollectionError, KubectlCollector
from aegis.engine import investigate
from aegis.evaluation import evaluate
from aegis.fixtures import cases, load_case
from aegis.llm import explain
from aegis.models import Baseline
from aegis.planner import PolicyError, capture_baseline, make_plan
from aegis.store import Store, plan_view, review_hash


def output(value):
    print(json.dumps(value, indent=2, default=lambda v: v.model_dump(mode="json")))


def parser():
    p = argparse.ArgumentParser(
        description="Aegis incident workbench; opt-in isolated lab executor"
    )
    p.add_argument("--db", type=Path, default=Path(".aegis/state.db"))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("fixtures")
    sub.add_parser(
        "demo", help="Run synthetic investigation and auto-approved export demonstration"
    )
    sub.add_parser("evaluate")
    i = sub.add_parser("investigate")
    source = i.add_mutually_exclusive_group(required=True)
    source.add_argument("--fixture", choices=[c["name"] for c in cases()])
    source.add_argument("--kubeconfig", type=Path)
    i.add_argument("--deployment", default="payment-api")
    i.add_argument(
        "--explain-model",
        help="Opt in to local Ollama prose only; requires a locally installed model",
    )
    b = sub.add_parser("baseline", help="Capture healthy live digest for operator review")
    b.add_argument("--kubeconfig", type=Path, required=True)
    b.add_argument("--deployment", default="payment-api")
    b.add_argument("--actor", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("incident_id")
    plan.add_argument("--baseline", type=Path, required=True)
    review = sub.add_parser("show-plan")
    review.add_argument("plan_id")
    approve = sub.add_parser("approve")
    approve.add_argument("plan_id")
    approve.add_argument("--review-hash", required=True)
    approve.add_argument("--actor", required=True)
    approve.add_argument("--purpose", choices=["export", "execute"], default="export")
    export = sub.add_parser("export")
    export.add_argument("plan_id")
    export.add_argument(
        "--kubeconfig", type=Path, help="Required for live proposals; recollects read-only evidence"
    )
    sub.add_parser("audit")
    execute = sub.add_parser("execute", help="Explicitly execute an approved local-lab rollback")
    execute.add_argument("plan_id")
    execute.add_argument("--reader-config", type=Path, required=True)
    execute.add_argument("--executor-config", type=Path, required=True)
    execute.add_argument("--timeout", type=float, default=90)
    execution = sub.add_parser("execution")
    execution.add_argument("plan_id")
    report = sub.add_parser("report")
    report.add_argument("incident_id")
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8000)
    return p


def run(args):
    if args.command == "fixtures":
        output(cases())
        return
    if args.command == "evaluate":
        output(evaluate())
        return
    if args.command == "serve":
        import uvicorn

        from aegis.api import create_app

        uvicorn.run(create_app(args.db), host="127.0.0.1", port=args.port, access_log=False)
        return
    store = Store(args.db)
    if args.command == "investigate":
        s = (
            load_case(args.fixture)
            if args.fixture
            else KubectlCollector(args.kubeconfig).collect(args.deployment)
        )
        result = {"id": store.add_incident(s), "snapshot": s, "diagnosis": investigate(s)}
        if args.explain_model:
            result["optional_llm"] = explain(result["diagnosis"], args.explain_model)
        output(result)
    elif args.command == "baseline":
        s = KubectlCollector(args.kubeconfig).collect(args.deployment)
        output(capture_baseline(s, args.actor))
    elif args.command == "plan":
        s = store.incident(args.incident_id)
        b = Baseline.model_validate_json(args.baseline.read_text())
        p = make_plan(s, b)
        store.add_plan(p, s)
        output(plan_view(p))
    elif args.command == "show-plan":
        output(plan_view(store.bundle(args.plan_id)[0]))
    elif args.command == "approve":
        output(
            {
                "approval_token": store.approve(
                    args.plan_id, args.review_hash, args.actor, args.purpose
                )
            }
        )
    elif args.command == "export":
        p, s = store.bundle(args.plan_id)
        if s.source == "live":
            if not args.kubeconfig:
                raise PolicyError("Live export requires read-only recollection with --kubeconfig")
            s = KubectlCollector(args.kubeconfig).collect(p.deployment)
        token = os.environ.get("AEGIS_APPROVAL_TOKEN", "")
        output(store.export(args.plan_id, token, s))
    elif args.command == "audit":
        output(store.audit())
    elif args.command == "execute":
        from aegis.executor import LabExecutor

        if not 1 <= args.timeout <= 180:
            raise PolicyError("Verification timeout must be between 1 and 180 seconds")
        result = LabExecutor(args.reader_config, args.executor_config).execute(
            store, args.plan_id, os.environ.get("AEGIS_APPROVAL_TOKEN", ""), args.timeout
        )
        output(result)
        if result["status"] != "verified":
            raise SystemExit(3)
    elif args.command == "execution":
        output(store.execution(args.plan_id))
    elif args.command == "report":
        from aegis.report import incident_report

        print(incident_report(args.incident_id, store.incident(args.incident_id)))
    elif args.command == "demo":
        s = load_case("bad-image")
        b = capture_baseline(load_case("healthy"), "synthetic-demo")
        incident = store.add_incident(s)
        p = make_plan(s, b)
        store.add_plan(p, s)
        blocked = False
        try:
            store.export(p.id, "unapproved", s)
        except PolicyError:
            blocked = True
        token = store.approve(p.id, review_hash(p), "synthetic-demo")
        artifact = store.export(p.id, token, s)
        replay_blocked = False
        try:
            store.export(p.id, token, s)
        except PolicyError:
            replay_blocked = True
        output(
            {
                "mode": "synthetic-only; demonstration auto-approval, no cluster contacted",
                "incident_id": incident,
                "diagnosis": investigate(s),
                "plan": plan_view(p),
                "unapproved_export_blocked": blocked,
                "approval_replay_blocked": replay_blocked,
                "artifact": artifact,
                "recovery": "NOT EXECUTED. Patch export is not recovery or proof of business health.",
            }
        )


def main():
    try:
        run(parser().parse_args())
    except (PolicyError, CollectionError, ValidationError, KeyError, OSError, RuntimeError) as exc:
        # Validation details may echo raw input: print only a bounded, known-safe category.
        message = (
            str(exc)
            if isinstance(exc, (PolicyError, CollectionError, RuntimeError))
            else "Invalid input, missing local file, or unknown identifier"
        )
        print(json.dumps({"error": message}), file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
