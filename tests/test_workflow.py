from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from pydantic import ValidationError

from aegis.fixtures import load_case
from aegis.models import now
from aegis.planner import PolicyError, capture_baseline, make_plan
from aegis.store import Store, review_hash


@pytest.fixture
def workflow(tmp_path):
    s = load_case("bad-image")
    b = capture_baseline(load_case("healthy"), "test-operator")
    p = make_plan(s, b)
    store = Store(tmp_path / "state.db")
    store.add_plan(p, s)
    return store, s, b, p


def test_approval_review_binding_replay_and_audit(workflow):
    store, s, _, p = workflow
    with pytest.raises(PolicyError, match="unused approval"):
        store.export(p.id, "no-token", s)
    with pytest.raises(PolicyError, match="hash"):
        store.approve(p.id, "0" * 64, "operator")
    token = store.approve(p.id, review_hash(p), "operator")
    with pytest.raises(PolicyError):
        store.approve(p.id, review_hash(p), "operator")
    with pytest.raises(PolicyError):
        store.export(p.id, "wrong-token", s)
    artifact = Store(store.path).export(p.id, token, s)
    assert artifact["mode"] == "synthetic-only"
    assert artifact["patch"][-1]["value"] == p.after_image
    assert [x["op"] for x in artifact["patch"]] == ["test"] * 4 + ["replace"]
    with pytest.raises(PolicyError):
        store.export(p.id, token, s)
    assert [a["action"] for a in store.audit()] == ["proposed", "approved", "exported"]
    assert token not in str(store.audit())


@pytest.mark.parametrize(
    "field,value",
    [
        ("resource_version", "99"),
        ("uid", "recreated-deployment"),
        ("image", "example.invalid/new:1"),
    ],
)
def test_changed_target_denies_export(workflow, field, value):
    store, s, _, p = workflow
    token = store.approve(p.id, review_hash(p), "operator")
    changed = s.model_copy(update={"deployment": s.deployment.model_copy(update={field: value})})
    with pytest.raises(PolicyError, match="changed"):
        store.export(p.id, token, changed)


def test_expiry_even_with_approved_token(workflow, monkeypatch):
    store, s, _, p = workflow
    token = store.approve(p.id, review_hash(p), "operator")
    monkeypatch.setattr("aegis.store.now", lambda: p.expires_at + timedelta(seconds=1))
    with pytest.raises(PolicyError, match="expired"):
        store.export(p.id, token, s)


def test_two_process_connections_cannot_export_twice(workflow):
    store, s, _, p = workflow
    token = store.approve(p.id, review_hash(p), "operator")

    def attempt(_):
        try:
            Store(store.path).export(p.id, token, s)
            return "exported"
        except PolicyError:
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["denied", "exported"]


def test_stale_future_and_incorrect_baselines(workflow):
    _, s, b, _ = workflow
    for age in [301, -60]:
        with pytest.raises(PolicyError):
            make_plan(s.model_copy(update={"collected_at": now() - timedelta(seconds=age)}), b)
    with pytest.raises(PolicyError, match="identity"):
        make_plan(s, b.model_copy(update={"uid": "other"}))
    with pytest.raises(PolicyError, match="24 hours"):
        make_plan(s, b.model_copy(update={"recorded_at": now() - timedelta(days=2)}))
    with pytest.raises(PolicyError):
        make_plan(
            s.model_copy(update={"deployment": s.deployment.model_copy(update={"image": b.image})}),
            b,
        )
    with pytest.raises(ValidationError):
        type(b).model_validate(b.model_dump() | {"image": "nginx:latest"})


@pytest.mark.parametrize(
    "case", ["oom", "crash-loop", "healthy", "missing-pods", "partial-rollout", "mixed-failures"]
)
def test_out_of_scope_remediation_denied(workflow, case):
    _, _, b, _ = workflow
    with pytest.raises(PolicyError):
        make_plan(load_case(case), b)


def test_capture_baseline_requires_health_and_digest():
    with pytest.raises(PolicyError):
        capture_baseline(load_case("bad-image"), "operator")
    s = load_case("healthy")
    s = s.model_copy(
        update={"pods": [s.pods[0].model_copy(update={"image_id": "containerd://sha256:unknown"})]}
    )
    with pytest.raises(ValidationError):
        capture_baseline(s, "operator")


def test_live_and_synthetic_baselines_cannot_mix(workflow):
    _, s, b, _ = workflow
    with pytest.raises(PolicyError, match="cannot be mixed"):
        make_plan(s.model_copy(update={"source": "live"}), b)
