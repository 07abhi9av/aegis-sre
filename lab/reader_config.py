"""Make a short-lived read-only config from the explicitly selected disposable lab."""
import json
import os
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
prefix = ["kubectl", "--kubeconfig", str(root / "generated/admin.kubeconfig"), "--context", "kind-aegis"]
# Trusted local lab setup only. Never pass an employer/production config to this helper.
config = json.loads(subprocess.check_output(prefix + ["config", "view", "--minify", "--raw", "-o", "json"]))
token = subprocess.check_output(prefix + ["-n", "aegis-demo", "create", "token", "aegis-reader", "--duration=1h"], text=True).strip()
config["users"] = [{"name": "aegis-reader", "user": {"token": token}}]
for context in config["contexts"]:
    context["context"]["user"] = "aegis-reader"
    context["context"]["namespace"] = "aegis-demo"
target = root / "generated/reader.kubeconfig"
fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as handle:
    json.dump(config, handle)
target.chmod(0o600)
print("Read-only lab configuration written; credentials omitted from output.")
