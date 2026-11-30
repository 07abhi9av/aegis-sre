"""Synthetic payments ledger: no accounts, real funds, or external services."""
import hashlib
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATABASE = os.environ.get("LEDGER_PATH", "/data/ledger.db")


def connect():
    db = sqlite3.connect(DATABASE, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS payments (key TEXT PRIMARY KEY, amount INTEGER NOT NULL, id TEXT NOT NULL)")
    return db


def authorize(key, amount):
    if not isinstance(key, str) or not 1 <= len(key) <= 100 or type(amount) is not int or not 0 < amount <= 1_000_000:
        return 400, {"error": "valid idempotency key and integer amount_cents required"}
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT amount,id FROM payments WHERE key=?", (key,)).fetchone()
        if old:
            if old[0] != amount:
                return 409, {"error": "idempotency conflict"}
            return 200, {"payment_id": old[1], "amount_cents": old[0], "replayed": True, "synthetic": True}
        ident = hashlib.sha256(key.encode()).hexdigest()[:24]
        db.execute("INSERT INTO payments VALUES(?,?,?)", (key, amount, ident))
        return 201, {"payment_id": ident, "amount_cents": amount, "replayed": False, "synthetic": True}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log request bodies, keys, or payment data.

    def send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            try:
                with connect() as db:
                    db.execute("SELECT count(*) FROM payments").fetchone()
                self.send(200, {"status": "ok", "synthetic": True})
            except sqlite3.Error:
                self.send(503, {"status": "ledger unavailable"})
        else:
            self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/payments":
            return self.send(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.send(400, {"error": "invalid body size"})
            body = json.loads(self.rfile.read(size))
            status, response = authorize(self.headers.get("Idempotency-Key"), body.get("amount_cents"))
            self.send(status, response)
        except (ValueError, AttributeError):
            self.send(400, {"error": "invalid JSON object"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()  # noqa: S104 -- isolated lab container, host port binds loopback
