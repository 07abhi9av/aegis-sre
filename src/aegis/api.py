import os
import secrets
from importlib.resources import files
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from aegis.engine import investigate
from aegis.fixtures import cases, load_case
from aegis.models import Baseline, Identifier, Model
from aegis.planner import PolicyError, make_plan
from aegis.store import Store, plan_view


class IncidentRequest(Model):
    fixture: str = Field(max_length=80)


class ApprovalRequest(Model):
    review_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    actor: Identifier


class ExportRequest(Model):
    token: str = Field(min_length=32, max_length=128)


def create_app(db_path: Path | None = None, api_token: str | None = None) -> FastAPI:
    token = api_token or os.environ.get("AEGIS_API_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("Set AEGIS_API_TOKEN to a random value of at least 32 characters")
    store = Store(db_path or Path(os.environ.get("AEGIS_DB", ".aegis/state.db")))
    app = FastAPI(
        title="Aegis SRE — local incident workbench",
        version="1.0.0",
        description="Incident workbench: replay workflows and read-only live evidence review. Cluster execution is a separate CLI with separate credentials.",
    )
    security = HTTPBearer(auto_error=False)

    def authenticate(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    ):
        if credentials is None or not secrets.compare_digest(
            credentials.credentials.encode(), token.encode()
        ):
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Valid bearer token required")

    router = APIRouter(dependencies=[Depends(authenticate)])

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def workbench():
        return HTMLResponse(
            files("aegis").joinpath("web/index.html").read_text(),
            headers={
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

    app.mount("/assets", StaticFiles(directory=str(files("aegis").joinpath("web"))), name="assets")

    @router.get("/incidents")
    def list_incidents(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return store.incidents(limit, offset)

    def replay_incident(ident: str):
        snapshot = store.incident(ident)
        if snapshot.source != "synthetic":
            raise PolicyError("Live evidence is CLI-only; replay API access refused")
        return snapshot

    def replay_bundle(ident: str):
        plan, snapshot = store.bundle(ident)
        if plan.source != "synthetic" or snapshot.source != "synthetic":
            raise PolicyError("Live proposals are CLI-only; replay API access refused")
        return plan, snapshot

    @app.exception_handler(PolicyError)
    async def policy_error(request: Request, exc: PolicyError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(KeyError)
    async def not_found(request: Request, exc: KeyError):
        return JSONResponse(status_code=404, content={"detail": "Resource not found"})

    @app.get("/healthz")
    def health():
        return {"status": "ok", "mode": "synthetic-replay", "cluster_writes": False}

    @router.get("/fixtures")
    def fixtures():
        return cases()

    @router.post("/incidents", status_code=201)
    def create_incident(body: IncidentRequest):
        try:
            s = load_case(body.fixture)
        except ValueError:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Fixture not found") from None
        ident = store.add_incident(s)
        return {"id": ident, "snapshot": s, "diagnosis": investigate(s)}

    @router.get("/incidents/{ident}")
    def get_incident(ident: str):
        s = store.incident(ident)
        return {"id": ident, "snapshot": s, "diagnosis": investigate(s)}

    @router.get("/incidents/{ident}/report", response_class=PlainTextResponse)
    def report(ident: str):
        from aegis.report import incident_report

        return incident_report(ident, store.incident(ident))

    @router.post("/incidents/{ident}/demo-plan", status_code=201)
    def demo_plan(ident: str):
        from aegis.planner import capture_baseline

        s = replay_incident(ident)
        p = make_plan(s, capture_baseline(load_case("healthy"), "synthetic-baseline"))
        store.add_plan(p, s)
        return plan_view(p)

    @router.post("/incidents/{ident}/plans", status_code=201)
    def propose(ident: str, baseline: Baseline):
        s = replay_incident(ident)
        p = make_plan(s, baseline)
        store.add_plan(p, s)
        return plan_view(p)

    @router.get("/plans/{ident}")
    def get_plan(ident: str):
        p, _ = replay_bundle(ident)
        return plan_view(p)

    @router.post("/plans/{ident}/approve")
    def approve(ident: str, body: ApprovalRequest):
        replay_bundle(ident)
        return {"approval_token": store.approve(ident, body.review_hash, body.actor)}

    @router.post("/plans/{ident}/export")
    def export(ident: str, body: ExportRequest):
        _, s = replay_bundle(ident)
        return store.export(ident, body.token, s)

    @router.get("/audit")
    def audit():
        return store.audit()

    app.include_router(router)
    return app
