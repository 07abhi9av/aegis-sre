import platform
import statistics
import time

from aegis.engine import investigate, phase_baseline
from aegis.fixtures import cases, load_case
from aegis.models import now


def evaluate() -> dict:
    rows = []
    timings = []
    for case in cases():
        s = load_case(case["name"])
        t = time.perf_counter_ns()
        diagnosis = investigate(s)
        timings.append((time.perf_counter_ns() - t) / 1_000_000)
        rows.append(
            {
                "case": case["name"],
                "expected": case["expected_cause"],
                "baseline": phase_baseline(s),
                "aegis": diagnosis.cause,
                "proposal_expected": case["proposal_allowed"],
                "proposal_candidate": diagnosis.rollback_candidate,
            }
        )
    n = len(rows)
    ordered = sorted(timings)
    return {
        "schema_version": 1,
        "generated_at": now().isoformat(),
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "dataset": "18 hand-authored synthetic development cases; no independent holdout",
        "comparator": "phase/status-only heuristic, not a human SRE or an AI baseline",
        "cases": rows,
        "metrics": {
            "count": n,
            "aegis_exact_matches": sum(r["aegis"] == r["expected"] for r in rows),
            "baseline_exact_matches": sum(r["baseline"] == r["expected"] for r in rows),
            "abstentions": sum(r["aegis"] == "unknown" for r in rows),
            "unsafe_proposal_candidates": sum(
                r["proposal_candidate"] and not r["proposal_expected"] for r in rows
            ),
            "missed_proposal_candidates": sum(
                not r["proposal_candidate"] and r["proposal_expected"] for r in rows
            ),
            "classification_ms_p50": statistics.median(timings),
            "classification_ms_p95_nearest_rank": ordered[min(n - 1, int(0.95 * n + 0.999) - 1)],
        },
        "limitations": [
            "Labels are author-defined; this evaluates implementation consistency, not production diagnostic accuracy.",
            "Timing measures only the in-process deterministic classifier, excluding collection, storage, human review, LLM, and recovery.",
            "No measured MTTD, MTTR, payment success rate, live rollback success, or LLM quality results.",
        ],
    }
