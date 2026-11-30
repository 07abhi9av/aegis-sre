from aegis.engine import investigate
from aegis.models import Snapshot


def incident_report(ident: str, s: Snapshot) -> str:
    d = investigate(s)
    rows = [
        "# Aegis incident packet",
        "",
        f"Incident: `{ident}`",
        f"Source: **{s.source}**",
        f"Collected: {s.collected_at.isoformat()}",
        f"Target: `{s.context}/{s.deployment.namespace}/{s.deployment.name}`",
        f"Evidence hash: `{s.fingerprint()}`",
        "",
        f"## Observed classification: {d.cause}",
        "",
        d.summary,
        "",
        "## Evidence",
        "",
    ]
    rows += [f"- `{f.ref}`: {f.fact}" for f in d.evidence]
    rows += ["", "## Next checks", ""] + [f"- {c}" for c in d.next_checks]
    rows += [
        "",
        "## Recovery boundary",
        "",
        f"Rollback candidate: **{str(d.rollback_candidate).lower()}**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.",
        "",
        "## Reproduce read-only collection",
        "",
        "```sh",
        f"aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment {s.deployment.name}",
        "```",
        "",
        "No logs, credentials, event messages, or arbitrary annotation text are included.",
    ]
    return "\n".join(rows) + "\n"
