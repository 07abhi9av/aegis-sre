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
                CREATE TABLE IF NOT EXISTS executions (
                    plan_id TEXT PRIMARY KEY, status TEXT NOT NULL, result TEXT NOT NULL);
            """)
            columns = {r[1] for r in db.execute("PRAGMA table_info(plans)")}
            if "purpose" not in columns:
                db.execute("ALTER TABLE plans ADD COLUMN purpose TEXT NOT NULL DEFAULT 'export'")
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
                "INSERT INTO plans(id,plan,snapshot,status,token_hash) VALUES(?,?,?,?,NULL)",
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

    def approve(self, ident: str, review_hash: str, actor: str, purpose: str = "export") -> str:
        TypeAdapter(Identifier).validate_python(actor)
        if purpose not in {"export", "execute"}:
            raise PolicyError("Unknown approval purpose")
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM plans WHERE id=?", (ident,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            p = Plan.model_validate_json(row["plan"])
            if purpose == "execute" and p.source != "live":
                raise PolicyError("Synthetic evidence cannot authorize live execution")
            if row["status"] != "proposed" or p.expires_at <= now():
                raise PolicyError("Plan expired or already approved/exported")
            if not secrets.compare_digest(
                hashlib.sha256(canonical(p.model_dump(mode="json")).encode()).hexdigest(),
                review_hash,
            ):
                raise PolicyError("Review hash does not match the exact plan")
            db.execute(
                "UPDATE plans SET status='approved',token_hash=?,purpose=? WHERE id=?",
                (hashlib.sha256(token.encode()).hexdigest(), purpose, ident),
            )
            self.audit_event(
                db, "approved" if purpose == "export" else "approved_execute", ident, actor
            )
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
            if (
                row["purpose"] != "export"
                or row["status"] != "approved"
                or not secrets.compare_digest(
                    row["token_hash"] or "", hashlib.sha256(token.encode()).hexdigest()
                )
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

    def claim_execution(self, ident: str, token: str, current: Snapshot) -> Plan:
        """Consume a capability BEFORE the first write. A crash never makes it reusable."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM plans WHERE id=?", (ident,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            p = Plan.model_validate_json(row["plan"])
            original = Snapshot.model_validate_json(row["snapshot"])
            if p.source != "live" or current.source != "live":
                raise PolicyError("Execution requires live evidence")
            if (
                row["purpose"] != "execute"
                or row["status"] != "approved"
                or not secrets.compare_digest(
                    row["token_hash"] or "", hashlib.sha256(token.encode()).hexdigest()
                )
            ):
                raise PolicyError(
                    "An unused execution approval is required; export tokens cannot execute"
                )
            if p.expires_at <= now():
                raise PolicyError("Plan expired")
            assert_fresh(current)
            if original.fingerprint() != p.snapshot_hash or original.model_dump(
                exclude={"collected_at"}
            ) != current.model_dump(exclude={"collected_at"}):
                raise PolicyError("Evidence changed since review")
            db.execute("UPDATE plans SET status='executing',token_hash=NULL WHERE id=?", (ident,))
            db.execute("INSERT INTO executions VALUES(?,?,?)", (ident, "executing", "{}"))
            self.audit_event(db, "execution_claimed", ident, "execution-token-holder")
            db.commit()
        return p

    def finish_execution(self, ident: str, status: str, result: dict):
        allowed = {
            "executing": {"applied", "failed", "uncertain"},
            "applied": {"verified", "verification_failed", "uncertain"},
        }
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM executions WHERE plan_id=?", (ident,)).fetchone()
            if not row or status not in allowed.get(row[0], set()):
                raise PolicyError("Invalid execution transition")
            db.execute(
                "UPDATE executions SET status=?,result=? WHERE plan_id=?",
                (status, canonical(result), ident),
            )
            db.execute("UPDATE plans SET status=? WHERE id=?", (status, ident))
            self.audit_event(db, "execution_" + status, ident, "local-executor")
            db.commit()

    def execution(self, ident: str) -> dict:
        with self.connect() as db:
            row = db.execute(
                "SELECT status,result FROM executions WHERE plan_id=?", (ident,)
            ).fetchone()
        if not row:
            raise KeyError("Execution not found")
        return {"plan_id": ident, "status": row[0], "result": json.loads(row[1])}

    def incidents(self, limit: int = 50, offset: int = 0) -> list[dict]:
        from aegis.engine import investigate

        with self.connect() as db:
            rows = db.execute(
                "SELECT id,snapshot FROM incidents ORDER BY rowid DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [
            {
                "id": r[0],
                "source": (s := Snapshot.model_validate_json(r[1])).source,
                "collected_at": s.collected_at.isoformat(),
                "deployment": s.deployment.name,
                "cause": investigate(s).cause,
                "rollback_candidate": investigate(s).rollback_candidate,
            }
            for r in rows
        ]

    def audit(self) -> list[dict]:
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]


def review_hash(plan: Plan) -> str:
    return hashlib.sha256(canonical(plan.model_dump(mode="json")).encode()).hexdigest()


def plan_view(plan: Plan) -> dict:
    return {"plan": json.loads(plan.model_dump_json()), "review_hash": review_hash(plan)}
