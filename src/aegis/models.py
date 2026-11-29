import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9.-]{0,252}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._:-]{1,253}$")]
Image = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9./:@_-]{0,511}$")]
Digest = Annotated[
    str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9./:_-]*@sha256:[a-f0-9]{64}$")
]
Cause = Literal["image_pull", "oom", "crash_loop", "scheduling", "healthy", "unknown"]
Reason = Literal[
    "ImagePullBackOff",
    "ErrImagePull",
    "CrashLoopBackOff",
    "OOMKilled",
    "Unschedulable",
    "Other",
    "None",
]


def now() -> datetime:
    return datetime.now(UTC)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Deployment(Model):
    name: Name
    namespace: Literal["aegis-demo"]
    uid: Identifier
    resource_version: Identifier
    generation: int = Field(ge=1)
    observed_generation: int = Field(ge=0)
    desired: int = Field(ge=0)
    available: int = Field(ge=0)
    updated: int = Field(ge=0)
    container: Name
    image: Image


class Pod(Model):
    uid: Identifier
    name: Name
    image: Image
    image_id: str = Field(default="", max_length=512)
    ready: bool
    phase: Literal["Pending", "Running", "Failed", "Succeeded", "Unknown"]
    waiting: Reason = "None"
    last_termination: Reason = "None"
    restarts: int = Field(ge=0)
    unschedulable: bool = False


class Snapshot(Model):
    source: Literal["synthetic", "live"]
    context: Literal["kind-aegis"]
    collected_at: AwareDatetime
    deployment: Deployment
    pods: list[Pod] = Field(max_length=100)
    complete: bool
    # Closed vocabulary. No logs, event messages, annotations, env values, or arbitrary prose.
    gaps: list[Literal["unsupported_shape", "missing_current_pods", "incomplete_status"]]

    def fingerprint(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class Finding(Model):
    ref: str
    fact: str


class Diagnosis(Model):
    cause: Cause
    summary: str
    evidence: list[Finding]
    next_checks: list[str]
    rollback_candidate: bool = False
    # Evidence strength, not a statistically calibrated probability.
    certainty: Literal["observed", "insufficient"]


class Baseline(Model):
    source: Literal["synthetic", "live"]
    context: Literal["kind-aegis"]
    namespace: Literal["aegis-demo"]
    deployment: Name
    uid: Identifier
    container: Name
    image: Digest
    approved_by: Identifier
    recorded_at: AwareDatetime


class Plan(Model):
    id: str
    snapshot_hash: str
    source: Literal["synthetic", "live"]
    context: Literal["kind-aegis"]
    namespace: Literal["aegis-demo"]
    deployment: Name
    uid: Identifier
    resource_version: Identifier
    before_image: Image
    after_image: Digest
    baseline: Baseline
    container: Name
    created_at: AwareDatetime
    expires_at: AwareDatetime
    # Only the deterministic planner can construct these operations.
    patch: list[dict]
    risk: str
    verification: list[str]


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
