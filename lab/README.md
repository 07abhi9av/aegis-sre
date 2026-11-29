# Optional disposable kind experiment

**Status: supplied for reproduction; not executed in the initial host validation.** Docker and kind were unavailable. Kubernetes state, image runtime behavior, RBAC, and actual recovery must be verified by running this experiment before claiming live support.

Requires a running local Docker engine, kind, kubectl, Python 3.11+, and the installed Aegis environment. Public images download without paid cloud, but consume local resources and network bandwidth. The sample is a tiny Python HTTP server named `payment-api`; it does not process payments. Its initial image tag is resolved to a running immutable repository digest when the healthy baseline is captured.

The [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/) describes local cluster prerequisites. Do not use employer credentials or infrastructure.

## Create and check read-only permissions

From the repository root with the Python environment activated:

```sh
sh lab/up.sh
kubectl --kubeconfig lab/generated/reader.kubeconfig --context kind-aegis -n aegis-demo auth can-i get deployment/payment-api
kubectl --kubeconfig lab/generated/reader.kubeconfig --context kind-aegis -n aegis-demo auth can-i patch deployment/payment-api
kubectl --kubeconfig lab/generated/reader.kubeconfig --context kind-aegis -n aegis-demo auth can-i get secrets
```

Expected answers are `yes`, `no`, `no`. Negative answers intentionally return a nonzero exit code. The reader config uses a one-hour ServiceAccount token; recreate it using `python lab/reader_config.py` if expired. The admin config is used only for explicit lab setup/failure injection/manual operator recovery. Neither script uses your default kubeconfig. Generated credential files are ignored by Git; do not publish them.

## Capture healthy evidence, then inject a missing image

```sh
aegis baseline --kubeconfig lab/generated/reader.kubeconfig --actor local-operator > lab/generated/baseline.json
aegis investigate --kubeconfig lab/generated/reader.kubeconfig
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo set image deployment/payment-api payment-api=example.invalid/aegis/payment-api:missing
```

Watch the rollout with `kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo get pods -w`, then stop the watch when the new pod reports `ErrImagePull` or `ImagePullBackOff`. Kubernetes's default rolling update may keep the old ready replica, so the first diagnosis can be `image_pull` with **no rollback candidate**. This is intentional: the conservative policy requires a fully unavailable rollout.

For this disposable experiment only, explicitly switch to `Recreate` to remove old serving capacity and reproduce that boundary:

```sh
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo patch deployment payment-api --type=merge -p '{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null}}}'
```

Observe zero available replicas and a current image-pull failure before proceeding. This is destructive to the synthetic service's availability and is not a production runbook.

## Investigate and review

```sh
aegis investigate --kubeconfig lab/generated/reader.kubeconfig > lab/generated/incident.json
python -c 'import json; d=json.load(open("lab/generated/incident.json")); print(d["id"]); print(d["diagnosis"])'
# Replace INCIDENT_ID with the printed id.
aegis plan INCIDENT_ID --baseline lab/generated/baseline.json > lab/generated/plan.json
cat lab/generated/plan.json
```

Within five minutes, inspect the exact context, Deployment UID, current image, baseline provenance, digest, patch tests, compatibility risk, and verification steps. The planner rejects unchanged image digests, incomplete evidence, and mismatched target identities. It does not prove compatibility.

```sh
# Use the reviewed plan id and review_hash exactly as printed.
aegis approve PLAN_ID --review-hash REVIEW_HASH --actor local-operator
# Put only the returned approval_token into this variable, without a command-line token argument.
read -r AEGIS_APPROVAL_TOKEN
export AEGIS_APPROVAL_TOKEN
aegis export PLAN_ID --kubeconfig lab/generated/reader.kubeconfig > lab/generated/artifact.json
unset AEGIS_APPROVAL_TOKEN
```

Export recollects live state and refuses any normalized evidence drift. Pod state/resourceVersion changes may require re-investigation and fresh approval. Do not edit stored versions or TTLs to work around a refusal.

## Optional manual operator recovery

Aegis stops at export. A human can apply the reviewed live proposal in this disposable lab, using the separate admin config. First verify `mode` is `live-proposal-only`, confirm the target and expiry, and extract the patch:

```sh
python -c 'import json; from datetime import datetime,timezone; a=json.load(open("lab/generated/artifact.json")); assert a["mode"] == "live-proposal-only"; assert datetime.fromisoformat(a["expires_at"]) > datetime.now(timezone.utc); print(json.dumps(a["patch"]))' > lab/generated/approved.patch.json
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo patch deployment payment-api --type=json --patch-file lab/generated/approved.patch.json
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo rollout status deployment/payment-api --timeout=120s
aegis investigate --kubeconfig lab/generated/reader.kubeconfig
```

The patch can fail if the target changed after export. Re-investigate and re-approve instead of removing tests. After success, independently confirm the approved digest and HTTP readiness. The expected classifier output is `healthy`; that alone does not prove application correctness. On a GitOps-managed system, use the owning Git review/reconciliation workflow instead of applying a live patch.

## Record actual observations and clean up

Record tool versions, timestamps, raw command exit status (without credentials), normalized snapshots, diagnosis, proposal/export refusals, and verification output. Keep generated files out of Git until reviewed for sensitive content. This repository does not include a fabricated successful kind transcript.

```sh
kind delete cluster --name aegis
```

Delete the ignored `lab/generated` folder afterward to remove lab credentials. This deletes only the named disposable kind cluster; no automatic cleanup or deletion runs as part of Aegis.
