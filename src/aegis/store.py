"""Single-user local workflow. SQLite transactions prevent replay across processes."""

import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from pydantic import TypeAdapter

from aegis.models import Identifier, Plan, Snapshot, canonical, now
from aegis.planner import PolicyError, assert_fresh


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS plans (
                    id TEXT PRIMARY KEY, plan TEXT NOT NULL, snapshot TEXT NOT NULL,
                    status TEXT NOT NULL, token_hash TEXT);
                CREATE TABLE IF NOT EXISTS audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                    action TEXT NOT NULL, target TEXT NOT NULL, actor TEXT NOT NULL);
            """)
        path.chmod(0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def audit_event(db, action, target, actor):
        db.execute(
            "INSERT INTO audit(at,action,target,actor) VALUES(?,?,?,?)",
            (now().isoformat(), action, target, actor),
        )

    def add_incident(self, s: Snapshot) -> str:
        ident = secrets.token_hex(16)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO incidents VALUES(?,?)", (ident, s.model_dump_json()))
            self.audit_event(db, "investigated", ident, "local")
            db.commit()
        return ident

    def incident(self, ident: str) -> Snapshot:
        with self.connect() as db:
            row = db.execute("SELECT snapshot FROM incidents WHERE id=?", (ident,)).fetchone()
        if not row:
            raise KeyError("Incident not found")
        return Snapshot.model_validate_json(row[0])

    def add_plan(self, p: Plan, s: Snapshot):
        if p.snapshot_hash != s.fingerprint():
            raise PolicyError("Plan/evidence mismatch")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO plans VALUES(?,?,?,?,NULL)",
                (p.id, p.model_dump_json(), s.model_dump_json(), "proposed"),
            )
            self.audit_event(db, "proposed", p.id, "local")
            db.commit()

    def bundle(self, ident: str) -> tuple[Plan, Snapshot]:
        with self.connect() as db:
            row = db.execute("SELECT plan,snapshot FROM plans WHERE id=?", (ident,)).fetchone()
        if not row:
            raise KeyError("Plan not found")
        return Plan.model_validate_json(row[0]), Snapshot.model_validate_json(row[1])

    def approve(self, ident: str, review_hash: str, actor: str) -> str:
        TypeAdapter(Identifier).validate_python(actor)
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM plans WHERE id=?", (ident,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            p = Plan.model_validate_json(row["plan"])
            if row["status"] != "proposed" or p.expires_at <= now():
                raise PolicyError("Plan expired or already approved/exported")
            if not secrets.compare_digest(
                hashlib.sha256(canonical(p.model_dump(mode="json")).encode()).hexdigest(),
                review_hash,
            ):
                raise PolicyError("Review hash does not match the exact plan")
            db.execute(
                "UPDATE plans SET status='approved',token_hash=? WHERE id=?",
                (hashlib.sha256(token.encode()).hexdigest(), ident),
            )
            self.audit_event(db, "approved", ident, actor)
            db.commit()
        return token

    def export(self, ident: str, token: str, current: Snapshot) -> dict:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM plans WHERE id=?", (ident,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            p = Plan.model_validate_json(row["plan"])
            original = Snapshot.model_validate_json(row["snapshot"])
            if row["status"] != "approved" or not secrets.compare_digest(
                row["token_hash"] or "", hashlib.sha256(token.encode()).hexdigest()
            ):
                raise PolicyError("A valid unused approval token is required")
            if p.expires_at <= now():
                raise PolicyError("Plan expired; investigate and approve again")
            assert_fresh(current)
            if (
                current.model_dump(exclude={"collected_at"})
                != original.model_dump(exclude={"collected_at"})
                or original.fingerprint() != p.snapshot_hash
            ):
                raise PolicyError("Evidence changed since review; create a new plan")
            artifact = {
                "schema_version": 1,
                "mode": "synthetic-only" if p.source == "synthetic" else "live-proposal-only",
                "plan_id": p.id,
                "context": p.context,
                "namespace": p.namespace,
                "deployment": p.deployment,
                "patch": p.patch,
                "expires_at": p.expires_at.isoformat(),
                "warning": p.risk,
            }
            db.execute("UPDATE plans SET status='exported',token_hash=NULL WHERE id=?", (ident,))
            self.audit_event(db, "exported", ident, "approval-token-holder")
            db.commit()
        return artifact

    def audit(self) -> list[dict]:
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]


def review_hash(plan: Plan) -> str:
    return hashlib.sha256(canonical(plan.model_dump(mode="json")).encode()).hexdigest()


def plan_view(plan: Plan) -> dict:
    return {"plan": json.loads(plan.model_dump_json()), "review_hash": review_hash(plan)}
