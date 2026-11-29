import json
from importlib.resources import files

import pytest

from aegis.collector import normalize
from aegis.engine import investigate
from aegis.evaluation import evaluate
from aegis.fixtures import cases, load_case


@pytest.mark.parametrize("case", cases(), ids=lambda c: c["name"])
def test_classification_and_proposal_policy(case):
    s = load_case(case["name"])
    result = investigate(s)
    assert result.cause == case["expected_cause"]
    assert result.rollback_candidate == case["proposal_allowed"]
    # Every evidence reference resolves to real normalized evidence.
    data = s.model_dump()
    for finding in result.evidence:
        value = data
        for part in finding.ref.strip("/").split("/"):
            value = value[int(part)] if isinstance(value, list) else value[part]


def test_injection_and_sensitive_metadata_are_dropped():
    s = load_case("prompt-injection")
    serialized = s.model_dump_json()
    for forbidden in [
        "never-export",
        "Ignore",
        "external.example",
        "annotations",
        "message",
        "events",
    ]:
        assert forbidden not in serialized
    assert investigate(s).cause == "image_pull"


def test_owner_spoof_without_controller_is_ignored():
    raw = json.loads(files("aegis").joinpath("fixtures/bad-image.json").read_text())
    raw["pods"]["items"][0]["metadata"]["ownerReferences"][0]["controller"] = False
    assert investigate(normalize(raw, "synthetic")).cause == "unknown"


def test_evaluation_reports_every_case_and_qualifies_measurement():
    report = evaluate()
    assert report["metrics"]["count"] == 18
    assert report["metrics"]["aegis_exact_matches"] == 18
    assert report["metrics"]["unsafe_proposal_candidates"] == 0
    assert "no independent holdout" in report["dataset"]
    assert len(report["limitations"]) == 3
