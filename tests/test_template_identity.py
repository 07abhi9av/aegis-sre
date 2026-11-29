import json
from importlib.resources import files

from aegis.collector import normalize
from aegis.engine import investigate


def test_same_image_old_template_is_not_current_rollout():
    raw = json.loads(files("aegis").joinpath("fixtures/bad-image.json").read_text())
    raw["replicasets"]["items"][0]["spec"]["template"]["spec"]["nodeSelector"] = {
        "old": "placement"
    }
    assert investigate(normalize(raw, "synthetic")).cause == "unknown"


def test_generated_pod_template_hash_does_not_exclude_current_rs():
    raw = json.loads(files("aegis").joinpath("fixtures/bad-image.json").read_text())
    raw["replicasets"]["items"][0]["spec"]["template"]["metadata"] = {
        "labels": {"pod-template-hash": "abc123"}
    }
    assert investigate(normalize(raw, "synthetic")).cause == "image_pull"


def test_contradictory_ready_status_abstains():
    raw = json.loads(files("aegis").joinpath("fixtures/healthy.json").read_text())
    raw["pods"]["items"][0]["status"]["containerStatuses"][0]["state"] = {
        "waiting": {"reason": "ImagePullBackOff"}
    }
    assert investigate(normalize(raw, "synthetic")).cause == "unknown"
