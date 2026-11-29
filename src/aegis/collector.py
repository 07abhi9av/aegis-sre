"""Read-only kubectl adapter. Persist only the small, allowlisted evidence model."""

import ipaddress
import json
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from aegis.models import Deployment, Name, Pod, Snapshot, now

REASONS = {
    "ImagePullBackOff",
    "ErrImagePull",
    "CrashLoopBackOff",
    "OOMKilled",
    "Unschedulable",
    "None",
}


class CollectionError(ValueError):
    pass


def reason(value: str) -> str:
    return value if value in REASONS else "Other"


def owns(obj: dict, uid: str, kind: str) -> bool:
    return any(
        r.get("uid") == uid and r.get("kind") == kind and r.get("controller") is True
        for r in obj.get("metadata", {}).get("ownerReferences", [])
    )


def template_identity(template: dict) -> dict:
    metadata = template.get("metadata", {})
    return {
        "spec": template.get("spec", {}),
        "labels": {k: v for k, v in metadata.get("labels", {}).items() if k != "pod-template-hash"},
        "annotations": metadata.get("annotations", {}),
    }


def normalize(raw: dict, source: str, collected_at=None) -> Snapshot:
    dep = raw["deployment"]
    meta, spec, status = dep["metadata"], dep["spec"], dep.get("status", {})
    containers = spec["template"]["spec"].get("containers", [])
    if not containers:
        raise CollectionError("Deployment has no supported container")
    c = containers[0]
    gaps = set()
    if len(containers) != 1 or spec["template"]["spec"].get("initContainers"):
        gaps.add("unsupported_shape")
    deployment = Deployment(
        name=meta["name"],
        namespace=meta["namespace"],
        uid=meta["uid"],
        resource_version=meta["resourceVersion"],
        generation=meta["generation"],
        observed_generation=status.get("observedGeneration", 0),
        desired=spec.get("replicas", 1),
        available=status.get("availableReplicas", 0),
        updated=status.get("updatedReplicas", 0),
        container=c["name"],
        image=c["image"],
    )
    rs_uids = {
        r["metadata"]["uid"]
        for r in raw["replicasets"]["items"]
        if r["metadata"].get("namespace") == deployment.namespace
        and owns(r, deployment.uid, "Deployment")
        and template_identity(r.get("spec", {}).get("template", {}))
        == template_identity(spec["template"])
    }
    pods = []
    for p in raw["pods"]["items"]:
        m = p["metadata"]
        if (
            m.get("namespace") != deployment.namespace
            or m.get("deletionTimestamp")
            or not any(owns(p, uid, "ReplicaSet") for uid in rs_uids)
        ):
            continue
        pc = p.get("spec", {}).get("containers", [])
        if (
            len(pc) != 1
            or pc[0].get("name") != c["name"]
            or pc[0].get("image") != c["image"]
            or p.get("spec", {}).get("initContainers")
        ):
            gaps.add("unsupported_shape")
            continue
        ps = p.get("status", {})
        statuses = [v for v in ps.get("containerStatuses", []) if v.get("name") == c["name"]]
        unschedulable = any(
            v.get("type") == "PodScheduled"
            and v.get("status") == "False"
            and v.get("reason") == "Unschedulable"
            for v in ps.get("conditions", [])
        )
        cs = statuses[0] if statuses else {}
        if (len(statuses) != 1 and not unschedulable) or (
            cs.get("ready") and "running" not in cs.get("state", {})
        ):
            gaps.add("incomplete_status")
        phase = ps.get("phase", "Unknown")
        pods.append(
            Pod(
                uid=m["uid"],
                name=m["name"],
                image=c["image"],
                image_id=cs.get("imageID", ""),
                ready=cs.get("ready", False),
                phase=phase
                if phase in {"Pending", "Running", "Failed", "Succeeded"}
                else "Unknown",
                waiting=reason(cs.get("state", {}).get("waiting", {}).get("reason", "None")),
                last_termination=reason(
                    cs.get("lastState", {}).get("terminated", {}).get("reason", "None")
                ),
                restarts=cs.get("restartCount", 0),
                unschedulable=unschedulable,
            )
        )
    if not pods:
        gaps.add("missing_current_pods")
    pods.sort(key=lambda p: p.uid)
    return Snapshot(
        source=source,
        context="kind-aegis",
        collected_at=collected_at or now(),
        deployment=deployment,
        pods=pods,
        complete=not gaps,
        gaps=sorted(gaps),
    )


class KubectlCollector:
    def __init__(self, kubeconfig: Path):
        if not kubeconfig.is_file():
            raise CollectionError("Provide a dedicated local lab kubeconfig file")
        self.prefix = [
            "kubectl",
            "--kubeconfig",
            str(kubeconfig.resolve()),
            "--context",
            "kind-aegis",
            "--request-timeout=5s",
        ]
        # Inspect configuration without connecting, or invoking credential plugins.
        config = self._run(["config", "view", "--minify", "-o", "json"])
        clusters = config.get("clusters", [])
        if len(clusters) != 1:
            raise CollectionError("Expected one local cluster")
        cluster = clusters[0]["cluster"]
        server = urlsplit(cluster.get("server", ""))
        try:
            local = ipaddress.ip_address(server.hostname or "").is_loopback
        except ValueError:
            local = False
        if (
            server.scheme != "https"
            or not local
            or server.username
            or server.password
            or cluster.get("proxy-url")
            or cluster.get("insecure-skip-tls-verify")
        ):
            raise CollectionError("Only a TLS-verified loopback kind API server is permitted")
        if any(
            u.get("user", {}).get("exec") or u.get("user", {}).get("auth-provider")
            for u in config.get("users", [])
        ):
            raise CollectionError(
                "Credential plugins are disabled; use a dedicated kind kubeconfig"
            )

    def _run(self, args: list[str]) -> dict:
        try:
            result = subprocess.run(self.prefix + args, capture_output=True, timeout=10, check=True)  # noqa: S603 -- fixed verbs, validated names, shell=False
            if len(result.stdout) > 2_000_000:
                raise CollectionError("Lab response exceeded evidence size budget")
            return json.loads(result.stdout)
        except (subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
            # Never echo kubectl output: it can contain addresses or credentials.
            raise CollectionError(
                "Read-only collection failed; check local RBAC, connectivity, and resource name"
            ) from exc

    def collect(self, deployment: str) -> Snapshot:
        TypeAdapter(Name).validate_python(deployment)
        start = now()
        raw = {
            "deployment": self._run(
                ["get", "deployment", deployment, "-n", "aegis-demo", "-o", "json"]
            ),
            "replicasets": self._run(["get", "replicasets", "-n", "aegis-demo", "-o", "json"]),
            "pods": self._run(["get", "pods", "-n", "aegis-demo", "-o", "json"]),
        }
        # Re-read identity and resourceVersion to detect a rollout changing during collection.
        after = self._run(["get", "deployment", deployment, "-n", "aegis-demo", "-o", "json"])
        before = raw["deployment"]["metadata"]
        if (before["uid"], before["resourceVersion"]) != (
            after["metadata"]["uid"],
            after["metadata"]["resourceVersion"],
        ):
            raise CollectionError("Deployment changed during collection; retry investigation")
        if (now() - start).total_seconds() > 30:
            raise CollectionError("Collection exceeded the consistency window")
        return normalize(raw, "live", start)
