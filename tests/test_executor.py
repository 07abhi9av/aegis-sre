import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace

import pytest

from aegis.executor import LabExecutor, PatchRejected
from aegis.fixtures import load_case
from aegis.models import now
from aegis.planner import PolicyError, capture_baseline, make_plan
from aegis.store import Store, review_hash


@pytest.fixture
def live_workflow(tmp_path):
    s = load_case("bad-image").model_copy(update={"source": "live"})
    b = capture_baseline(load_case("healthy"), "operator").model_copy(update={"source": "live"})
    p = make_plan(s, b)
    store = Store(tmp_path / "state.db")
    store.add_plan(p, s)
    return store, s, b, p


class FakeExecutor(LabExecutor):
    def __init__(self, before, fault=None):
        self.state = before
        self.reader = self.writer = SimpleNamespace(collect=lambda _: self.state)
        self.calls = []
        self.fault = fault

    def patch(self, p, dry_run):
        self.calls.append(dry_run)
        if self.fault == "rejected":
            raise PatchRejected("rejected")
        if not dry_run:
            if self.fault == "timeout":
                raise subprocess.TimeoutExpired("kubectl", 10)
            if self.fault == "crash":
                raise KeyboardInterrupt()
            if self.fault != "not_ready":
                self.state = load_case("healthy").model_copy(update={"source": "live"})


def test_execute_verify_and_never_replay(live_workflow):
    store, s, _, p = live_workflow
    executor = FakeExecutor(s)
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    result = executor.execute(store, p.id, token)
    assert result["status"] == "verified"
    assert executor.calls == [True, False]
    with pytest.raises(PolicyError):
        executor.execute(store, p.id, token)
    assert executor.calls == [True, False]
    assert [e["action"] for e in store.audit()] == [
        "proposed",
        "approved_execute",
        "execution_claimed",
        "execution_applied",
        "execution_verified",
    ]
    assert token not in str(store.audit())


def test_export_approval_cannot_authorize_execute(live_workflow):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "export")
    executor = FakeExecutor(s)
    with pytest.raises(PolicyError, match="execution approval"):
        executor.execute(store, p.id, token)
    assert not executor.calls


def test_execute_approval_cannot_authorize_export(live_workflow):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    with pytest.raises(PolicyError):
        store.export(p.id, token, s)


@pytest.mark.parametrize(
    "fault,status,expected_calls",
    [
        ("rejected", "failed", [True]),
        ("timeout", "uncertain", [True, False]),
        ("not_ready", "verification_failed", [True, False]),
    ],
)
def test_rejection_transport_uncertainty_and_failed_verification(
    live_workflow, fault, status, expected_calls
):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    executor = FakeExecutor(s, fault)
    assert executor.execute(store, p.id, token, timeout=0)["status"] == status
    assert executor.calls == expected_calls
    with pytest.raises(PolicyError):
        executor.execute(store, p.id, token)
    assert executor.calls == expected_calls


def test_crash_after_claim_leaves_no_reusable_approval(live_workflow):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    executor = FakeExecutor(s, "crash")
    with pytest.raises(KeyboardInterrupt):
        executor.execute(store, p.id, token)
    assert Store(store.path).execution(p.id)["status"] == "executing"
    with pytest.raises(PolicyError):
        executor.execute(Store(store.path), p.id, token)


def test_concurrent_execution_claim_has_one_winner(live_workflow):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")

    def claim(_):
        try:
            Store(store.path).claim_execution(p.id, token, s)
            return "claimed"
        except PolicyError:
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim, range(2))) == ["claimed", "denied"]


def test_tampered_patch_never_reaches_cluster(live_workflow):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    data = p.model_dump(mode="json")
    data["patch"].append({"op": "replace", "path": "/spec/replicas", "value": 0})
    with store.connect() as db:
        db.execute("UPDATE plans SET plan=? WHERE id=?", (json.dumps(data), p.id))
    executor = FakeExecutor(s)
    with pytest.raises(PolicyError, match="deterministic policy"):
        executor.execute(store, p.id, token)
    assert not executor.calls


def test_expiry_and_evidence_drift_prevent_claim(live_workflow, monkeypatch):
    store, s, _, p = live_workflow
    token = store.approve(p.id, review_hash(p), "operator", "execute")
    changed = s.model_copy(
        update={"deployment": s.deployment.model_copy(update={"resource_version": "99"})}
    )
    with pytest.raises(PolicyError, match="changed"):
        store.claim_execution(p.id, token, changed)
    monkeypatch.setattr("aegis.store.now", lambda: now() + timedelta(minutes=10))
    with pytest.raises(PolicyError, match="expired"):
        store.claim_execution(p.id, token, s)


def test_synthetic_packet_cannot_authorize_execution(tmp_path):
    s = load_case("bad-image")
    b = capture_baseline(load_case("healthy"), "operator")
    p = make_plan(s, b)
    store = Store(tmp_path / "state.db")
    store.add_plan(p, s)
    with pytest.raises(PolicyError, match="Synthetic"):
        store.approve(p.id, review_hash(p), "operator", "execute")
