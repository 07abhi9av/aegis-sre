"""Start the loopback API with a persistent private local token; never print the token."""

import os
import secrets
import sys
from pathlib import Path

repository = Path(__file__).resolve().parents[1]
os.chdir(repository)
os.umask(0o077)
state = repository / ".aegis"
state.mkdir(exist_ok=True)
token_file = state / "api-token"
token = os.environ.get("AEGIS_API_TOKEN")
if not token:
    token = token_file.read_text().strip() if token_file.exists() else secrets.token_urlsafe(32)
if len(token) < 32:
    raise SystemExit("Local API token is too short. Remove .aegis/api-token and start again.")
token_file.write_text(token + "\n")
token_file.chmod(0o600)
environment = os.environ.copy()
environment["AEGIS_API_TOKEN"] = token
print("Starting Aegis at http://127.0.0.1:8000/ (API reference: /docs)", flush=True)
print(
    "Use the token in .aegis/api-token to authorize. The token is not printed or committed.",
    flush=True,
)
os.execve(sys.executable, [sys.executable, "-m", "aegis.cli", "serve"], environment)  # noqa: S606 -- trusted current interpreter and fixed module/arguments
