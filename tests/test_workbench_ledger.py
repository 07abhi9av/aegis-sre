import importlib.util
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from aegis.api import create_app


@pytest.fixture
def ledger(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "ledger", Path(__file__).resolve().parents[1] / "lab/app.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.DATABASE = str(tmp_path / "ledger.db")
    return module


def test_idempotency_conflict_and_reopen(ledger):
    status, first = ledger.authorize("synthetic-key", 1200)
    assert status == 201
    status, replay = ledger.authorize("synthetic-key", 1200)
    assert status == 200 and replay["replayed"] and replay["payment_id"] == first["payment_id"]
    assert ledger.authorize("synthetic-key", 999)[0] == 409
    with sqlite3.connect(ledger.DATABASE) as db:
        assert db.execute("SELECT count(*) FROM payments").fetchone()[0] == 1


def test_concurrent_ledger_requests_create_one_record(ledger):
    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(lambda _: ledger.authorize("concurrent-key", 1000), range(6)))
    assert sorted(o[0] for o in outcomes) == [200] * 5 + [201]
    assert len({o[1]["payment_id"] for o in outcomes}) == 1


@pytest.mark.parametrize(
    "key,amount", [(None, 100), ("a", True), ("a", -1), ("a", 0), ("a", "100"), ("a" * 101, 100)]
)
def test_invalid_payment_data_is_rejected(ledger, key, amount):
    assert ledger.authorize(key, amount)[0] == 400


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_workbench_assets_and_full_review_flow(tmp_path):
    token = "test-workbench-" + "x" * 40
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(tmp_path / "state.db", token)),
        base_url="http://test",
    ) as client:
        page = await client.get("/")
        assert page.status_code == 200 and "Reliability workbench" in page.text
        assert "default-src 'self'" in page.headers["Content-Security-Policy"]
        assert token not in page.text
        for asset in ["style.css", "app.js"]:
            assert (await client.get(f"/assets/{asset}")).status_code == 200
        assert (await client.get("/incidents")).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        assert (await client.get("/incidents?limit=101")).status_code == 422
        packet = (await client.post("/incidents", json={"fixture": "bad-image"})).json()
        ident = packet["id"]
        assert (await client.get("/incidents")).json()[0]["id"] == ident
        report = await client.get(f"/incidents/{ident}/report")
        assert "image_pull" in report.text and "synthetic" in report.text
        proposal = (await client.post(f"/incidents/{ident}/demo-plan", json={})).json()
        pid = proposal["plan"]["id"]
        approval = await client.post(
            f"/plans/{pid}/approve",
            json={"review_hash": proposal["review_hash"], "actor": "workbench-reviewer"},
        )
        exported = await client.post(
            f"/plans/{pid}/export", json={"token": approval.json()["approval_token"]}
        )
        assert exported.json()["mode"] == "synthetic-only"
        assert (await client.post("/execute", json={})).status_code == 404
