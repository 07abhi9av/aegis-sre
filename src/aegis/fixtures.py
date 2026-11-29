import json
from importlib.resources import files

from aegis.collector import normalize


def cases() -> list[dict]:
    return json.loads(files("aegis").joinpath("fixtures/cases.json").read_text())


def load_case(name: str):
    case = next((c for c in cases() if c["name"] == name), None)
    if case is None:
        raise ValueError("Unknown fixture name")
    raw = json.loads(files("aegis").joinpath(f"fixtures/{name}.json").read_text())
    return normalize(raw, "synthetic")
