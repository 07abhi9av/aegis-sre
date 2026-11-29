from aegis.models import Diagnosis, Finding, Snapshot

SUMMARIES = {
    "image_pull": "Current rollout containers cannot pull their configured image. The registry, credentials, network, and image reference still need investigation.",
    "oom": "Unready current containers report a previous OOMKilled termination; memory exhaustion is observed, but its underlying cause is unproven.",
    "crash_loop": "Current containers are repeatedly failing. Exit diagnostics are needed before choosing a remediation.",
    "scheduling": "Current pods report PodScheduled=False with reason Unschedulable. Placement constraints or capacity require investigation.",
    "healthy": "The observed rollout has its desired available replicas and ready current pods.",
    "unknown": "Evidence is incomplete, contradictory, or outside the supported single-container rollout scope. No remediation is proposed.",
}
CHECKS = {
    "image_pull": [
        "Verify the image exists and is accessible from the cluster.",
        "Check registry authentication and connectivity without exporting credentials.",
        "Compare the rollout image with an operator-recorded healthy digest.",
    ],
    "oom": [
        "Inspect memory limits and usage history.",
        "Determine whether workload growth or a release regression caused the OOM; do not blindly raise limits.",
    ],
    "crash_loop": [
        "Review sanitized application exit diagnostics locally.",
        "Check configuration and dependency health.",
    ],
    "scheduling": ["Review node capacity, quotas, affinity, and taints."],
    "healthy": [
        "Confirm service-level success and latency; pod readiness alone does not prove payment correctness."
    ],
    "unknown": [
        "Collect complete evidence and investigate manually. Do not infer health from missing data."
    ],
}


def investigate(s: Snapshot) -> Diagnosis:
    d = s.deployment
    facts = [
        Finding(ref="/deployment/image", fact=f"Rollout image: {d.image}"),
        Finding(
            ref="/deployment/available",
            fact=f"Available {d.available}/{d.desired}; observed generation {d.observed_generation}/{d.generation}",
        ),
    ]
    causes = set()
    healthy = []
    for i, p in enumerate(s.pods):
        cause = None
        if not p.ready:
            if p.waiting in {"ImagePullBackOff", "ErrImagePull"}:
                cause = "image_pull"
            elif p.last_termination == "OOMKilled" and p.restarts > 0:
                cause = "oom"
            elif p.waiting == "CrashLoopBackOff":
                cause = "crash_loop"
            elif p.unschedulable:
                cause = "scheduling"
            else:
                cause = "unknown"
        if cause:
            causes.add(cause)
        healthy.append(p.ready and p.phase == "Running")
        facts.append(
            Finding(
                ref=f"/pods/{i}",
                fact=f"{p.name}: ready={p.ready}, waiting={p.waiting}, last termination={p.last_termination}, unschedulable={p.unschedulable}, restarts={p.restarts}",
            )
        )
    cause = "unknown"
    if s.complete and not s.gaps and d.observed_generation >= d.generation and d.desired > 0:
        if len(causes) == 1:
            cause = next(iter(causes))
        elif (
            not causes
            and len(s.pods) >= d.desired
            and all(healthy)
            and d.available >= d.desired
            and d.updated == d.desired
        ):
            cause = "healthy"
    candidate = (
        cause == "image_pull" and not any(healthy) and d.available == 0 and len(s.pods) >= d.desired
    )
    return Diagnosis(
        cause=cause,
        summary=SUMMARIES[cause],
        evidence=facts,
        next_checks=CHECKS[cause],
        rollback_candidate=candidate,
        certainty="insufficient" if cause == "unknown" else "observed",
    )


def phase_baseline(s: Snapshot) -> str:
    """Deliberately simple comparator: the common pod-phase/status-only first glance."""
    if not s.pods:
        return "unknown"
    p = s.pods[0]
    if p.phase == "Pending":
        return "scheduling"
    if p.waiting == "CrashLoopBackOff":
        return "crash_loop"
    if p.phase == "Running" and p.ready:
        return "healthy"
    return "unknown"
