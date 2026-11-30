import secrets
from datetime import timedelta

from aegis.engine import investigate
from aegis.models import Baseline, Plan, Snapshot, now


class PolicyError(ValueError):
    pass


def assert_fresh(snapshot: Snapshot, at=None):
    age = ((at or now()) - snapshot.collected_at).total_seconds()
    if age < -5 or age > 300:
        raise PolicyError("Evidence is stale or future-dated; investigate again")


def make_plan(s: Snapshot, b: Baseline, at=None) -> Plan:
    at = at or now()
    assert_fresh(s, at)
    d = s.deployment
    if s.source != b.source:
        raise PolicyError("Synthetic and live evidence/baselines cannot be mixed")
    if not investigate(s).rollback_candidate:
        raise PolicyError(
            "Policy permits proposals only for complete, fully unavailable image-pull rollouts"
        )
    if (s.context, d.namespace, d.name, d.uid, d.container) != (
        b.context,
        b.namespace,
        b.deployment,
        b.uid,
        b.container,
    ):
        raise PolicyError("Healthy baseline does not match target identity")
    baseline_age = (at - b.recorded_at).total_seconds()
    if baseline_age < 0 or baseline_age > 86400:
        raise PolicyError("Healthy baseline must be recorded within the last 24 hours")
    if d.image == b.image:
        raise PolicyError("Baseline equals failing image; rollback cannot address this symptom")
    patch = [
        {"op": "test", "path": "/metadata/uid", "value": d.uid},
        {"op": "test", "path": "/metadata/resourceVersion", "value": d.resource_version},
        {"op": "test", "path": "/spec/template/spec/containers/0/name", "value": d.container},
        {"op": "test", "path": "/spec/template/spec/containers/0/image", "value": d.image},
        {"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": b.image},
    ]
    return Plan(
        id=secrets.token_hex(16),
        snapshot_hash=s.fingerprint(),
        source=s.source,
        context=s.context,
        namespace=d.namespace,
        deployment=d.name,
        uid=d.uid,
        resource_version=d.resource_version,
        before_image=d.image,
        after_image=b.image,
        baseline=b,
        container=d.container,
        created_at=at,
        expires_at=min(at + timedelta(minutes=5), s.collected_at + timedelta(minutes=5)),
        patch=patch,
        risk="A previous healthy digest does not prove business or schema compatibility. Review compatibility before approval. Export is the default; a separate execution approval and dedicated local-lab write credential are required for the CLI executor. For GitOps, change the desired image in Git instead of applying an out-of-band patch.",
        verification=[
            "Deployment observedGeneration reaches generation and all desired replicas are updated/available.",
            "Current pods are ready and reference the approved digest.",
            "Verify application success rate, latency, and payment correctness independently; readiness is insufficient.",
        ],
    )


def capture_baseline(s: Snapshot, actor: str) -> Baseline:
    assert_fresh(s)
    if investigate(s).cause != "healthy":
        raise PolicyError("Baseline capture requires a fully healthy observed rollout")
    images = {p.image_id.removeprefix("docker-pullable://") for p in s.pods}
    if len(images) != 1:
        raise PolicyError("Expected one consistent running image digest")
    d = s.deployment
    return Baseline(
        source=s.source,
        context=s.context,
        namespace=d.namespace,
        deployment=d.name,
        uid=d.uid,
        container=d.container,
        image=images.pop(),
        approved_by=actor,
        recorded_at=now(),
    )
