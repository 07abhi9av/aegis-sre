import json
import subprocess
import sys

import httpx
import pytest

from aegis.api import create_app
from aegis.fixtures import load_case
from aegis.planner import capture_baseline, make_plan
from aegis.store import Store, review_hash


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_api_full_flow_with_auth(tmp_path):
    token = "test-only-" + "x" * 40
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(tmp_path / "api.db", token)),
        base_url="http://test",
    ) as client:
        assert (await client.get("/healthz")).json()["cluster_writes"] is False
        assert (await client.get("/fixtures")).status_code == 401
        assert (
            await client.get("/fixtures", headers=[(b"authorization", b"Bearer \xff")])
        ).status_code == 401
        client.headers["Authorization"] = f"Bearer {token}"
        assert len((await client.get("/fixtures")).json()) == 18
        assert (
            await client.post("/incidents", json={"fixture": "../../etc/passwd"})
        ).status_code == 404
        incident = await client.post("/incidents", json={"fixture": "bad-image"})
        assert incident.status_code == 201
        ident = incident.json()["id"]
        b = capture_baseline(load_case("healthy"), "reviewer")
        response = await client.post(f"/incidents/{ident}/plans", json=b.model_dump(mode="json"))
        assert response.status_code == 201
        plan = response.json()
        pid = plan["plan"]["id"]
        assert (
            await client.post(f"/plans/{pid}/export", json={"token": "x" * 40})
        ).status_code == 409
        approval = await client.post(
            f"/plans/{pid}/approve", json={"actor": "reviewer", "review_hash": plan["review_hash"]}
        )
        assert approval.status_code == 200
        body = {"token": approval.json()["approval_token"]}
        assert (await client.post(f"/plans/{pid}/export", json=body)).status_code == 200
        assert (await client.post(f"/plans/{pid}/export", json=body)).status_code == 409
        assert (await client.get("/incidents/missing")).status_code == 404
        assert (await client.post("/execute")).status_code == 404
        assert len((await client.get("/audit")).json()) == 4


def test_api_refuses_unset_auth(tmp_path, monkeypatch):
    monkeypatch.delenv("AEGIS_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        create_app(tmp_path / "api.db")


@pytest.mark.anyio
async def test_replay_api_cannot_bypass_live_recollection(tmp_path):
    path = tmp_path / "shared.db"
    store = Store(path)
    s = load_case("bad-image").model_copy(update={"source": "live"})
    b = capture_baseline(load_case("healthy"), "operator").model_copy(update={"source": "live"})
    ident = store.add_incident(s)
    p = make_plan(s, b)
    store.add_plan(p, s)
    token = "test-only-" + "x" * 40
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(path, token)),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        assert (await client.get(f"/incidents/{ident}")).status_code == 200
        assert (await client.get(f"/incidents/{ident}/report")).status_code == 200
        assert (await client.post(f"/incidents/{ident}/demo-plan", json={})).status_code == 409
        assert (
            await client.post(f"/incidents/{ident}/plans", json=b.model_dump(mode="json"))
        ).status_code == 409
        assert (await client.get(f"/plans/{p.id}")).status_code == 409
        assert (
            await client.post(
                f"/plans/{p.id}/approve", json={"actor": "operator", "review_hash": review_hash(p)}
            )
        ).status_code == 409
        approval = store.approve(p.id, review_hash(p), "operator")
        assert (
            await client.post(f"/plans/{p.id}/export", json={"token": approval})
        ).status_code == 409


def test_runnable_cli_demo_and_evaluation(tmp_path):
    result = subprocess.run(  # noqa: S603 -- fixed local module
        [sys.executable, "-m", "aegis.cli", "--db", str(tmp_path / "demo.db"), "demo"],
        check=True,
        capture_output=True,
        text=True,
    )
    demo = json.loads(result.stdout)
    assert demo["diagnosis"]["cause"] == "image_pull"
    assert demo["unapproved_export_blocked"]
    assert demo["approval_replay_blocked"]
    assert "NOT EXECUTED" in demo["recovery"]
    result = subprocess.run(  # noqa: S603 -- fixed local module
        [sys.executable, "-m", "aegis.cli", "evaluate"], check=True, capture_output=True, text=True
    )
    assert json.loads(result.stdout)["metrics"]["count"] == 18
