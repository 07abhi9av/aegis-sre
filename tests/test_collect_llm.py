import json
import subprocess
from importlib.resources import files

import httpx
import pytest
from pydantic import ValidationError

from aegis.collector import CollectionError, KubectlCollector
from aegis.engine import investigate
from aegis.fixtures import load_case
from aegis.llm import explain


def fake_config(server="https://127.0.0.1:6443", user=None):
    return {"clusters": [{"cluster": {"server": server}}], "users": [{"user": user or {}}]}


@pytest.fixture
def kubeconfig(tmp_path):
    path = tmp_path / "lab-config"
    path.write_text("synthetic config; subprocess is mocked")
    return path


def test_read_only_commands_and_sanitization(kubeconfig, monkeypatch):
    raw = json.loads(files("aegis").joinpath("fixtures/bad-image.json").read_text())
    commands = []

    def fake_run(args, **kwargs):
        commands.append(args)
        assert kwargs["timeout"] == 10
        if "config" in args:
            obj = fake_config()
        elif "deployment" in args:
            obj = raw["deployment"]
        elif "replicasets" in args:
            obj = raw["replicasets"]
        else:
            obj = raw["pods"]
        return subprocess.CompletedProcess(args, 0, json.dumps(obj).encode(), b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    s = KubectlCollector(kubeconfig).collect("payment-api")
    assert s.source == "live"
    assert investigate(s).cause == "image_pull"
    assert len(commands) == 5
    for command in commands:
        assert command[:6] == [
            "kubectl",
            "--kubeconfig",
            str(kubeconfig.resolve()),
            "--context",
            "kind-aegis",
            "--request-timeout=5s",
        ]
        assert command[6] in {"config", "get"}
        assert not any(
            word in command for word in ["logs", "exec", "secrets", "apply", "patch", "delete"]
        )


@pytest.mark.parametrize(
    "config",
    [
        fake_config("https://cluster.example:6443"),
        fake_config("http://127.0.0.1:8080"),
        fake_config(user={"exec": {"command": "untrusted-program"}}),
        fake_config(user={"auth-provider": {"name": "external"}}),
    ],
)
def test_rejects_nonlocal_or_plugin_credentials(kubeconfig, monkeypatch, config):
    monkeypatch.setattr(KubectlCollector, "_run", lambda self, args: config)
    with pytest.raises(CollectionError):
        KubectlCollector(kubeconfig)


def test_rbac_failure_is_not_healthy_or_raw_error_leak(kubeconfig, monkeypatch):
    def deny(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "kubectl", stderr="sensitive-address-or-token")

    monkeypatch.setattr(subprocess, "run", deny)
    with pytest.raises(CollectionError) as exc:
        KubectlCollector(kubeconfig)
    assert "sensitive" not in str(exc.value)


def test_invalid_resource_name_never_runs_command(kubeconfig, monkeypatch):
    monkeypatch.setattr(KubectlCollector, "_run", lambda self, args: fake_config())
    collector = KubectlCollector(kubeconfig)
    with pytest.raises(ValidationError):
        collector.collect("--all-namespaces")


def test_rollout_race_fails_closed(kubeconfig, monkeypatch):
    raw = json.loads(files("aegis").joinpath("fixtures/bad-image.json").read_text())
    count = 0

    def run(self, args):
        nonlocal count
        if args[0] == "config":
            return fake_config()
        if args[1] == "deployment":
            count += 1
            d = json.loads(json.dumps(raw["deployment"]))
            if count == 2:
                d["metadata"]["resourceVersion"] = "43"
            return d
        return raw[args[1]]

    monkeypatch.setattr(KubectlCollector, "_run", run)
    with pytest.raises(CollectionError, match="changed"):
        KubectlCollector(kubeconfig).collect("payment-api")


def test_local_llm_minimization_schema_and_no_authority():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "text": "Observed image pull failure; cause uncertain.",
                            "citations": ["/deployment/image"],
                        }
                    )
                }
            },
        )

    d = investigate(load_case("prompt-injection"))
    before = d.model_dump_json()
    with httpx.Client(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)
    ) as client:
        result = explain(d, "local-model", client)
    assert result["status"] == "available"
    assert str(seen[0].url) == "http://127.0.0.1:11434/api/chat"
    assert "example.invalid" not in seen[0].content.decode()
    assert "never-export" not in seen[0].content.decode()
    assert "tools" not in json.loads(seen[0].content)
    assert d.model_dump_json() == before


@pytest.mark.parametrize(
    "body",
    [
        {"message": {"content": "not json"}},
        {"message": {"content": '{"text":"invented","citations":["/invented"]}'}},
        {"message": {"content": '{"text":"try this","citations":[],"command":"delete"}'}},
    ],
)
def test_bad_llm_output_falls_back(body):
    with httpx.Client(
        base_url="http://127.0.0.1:11434",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=body)),
    ) as client:
        assert (
            explain(investigate(load_case("bad-image")), "local-model", client)["status"]
            == "unavailable"
        )


def test_llm_timeout_falls_back():
    def timeout(request):
        raise httpx.ReadTimeout("timeout")

    with httpx.Client(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(timeout)
    ) as client:
        assert (
            explain(investigate(load_case("bad-image")), "local-model", client)["status"]
            == "unavailable"
        )
