# Reproducible local Kubernetes laboratory

This lab has been executed on Apple Silicon with Colima, kind v0.33.0 and Kubernetes v1.37.0. [The recorded experiment](../evaluation/live/latest.json) contains actual observations. All workload data is synthetic; no money is moved or external payment provider called.

## Setup

Use the README environment. On a Mac without Docker Desktop:

```sh
brew install colima docker kind
colima start aegis --cpus 2 --memory 4 --disk 20 --vm-type vz --mount none --ssh-config=false --activate=false
export DOCKER_HOST="unix://$HOME/.colima/aegis/docker.sock"
sh lab/up.sh
python scripts/validate_live.py
```

With a working Docker engine on Linux, skip Colima and run the last two commands. Activate the repository Python environment first. `lab/up.sh` creates only the named `aegis` cluster with a dedicated kubeconfig; it fails if that name already exists. Do not substitute a production or employer configuration. The application port is loopback-only at `http://127.0.0.1:18080`. The workload uses Recreate to make the fault/recovery availability boundary deterministic; it is not a recommended production rollout strategy.

The synthetic service persists an idempotency ledger on a local PVC. `POST /payments` accepts an `Idempotency-Key` and integer `amount_cents`; duplicate identical requests return the same payment ID, conflicting amounts return 409. This demonstrates one recovery invariant, not payment correctness or compliance.

## What the harness does

The harness refreshes short-lived generated reader/executor tokens, records healthy evidence, verifies reader RBAC denial for patch and Secrets, compares raw manual telemetry collection with a normalized packet, injects an invalid image, tests approval/stale-evidence refusal, explicitly auto-approves one disposable-lab rollback, verifies the running digest and ledger replay/conflict behavior, and tests real crash-loop/OOM/scheduling failures with remediation refusal. It restores a healthy workload at the end. No human-review or production-MTTR claim is made.

Evidence is saved under `evaluation/live/`; credential files stay under ignored `lab/generated/`. Review report changes before committing them. On failures, inspect local state rather than replacing recorded results. The first admission-refused injection attempt is preserved alongside the successful run.

## Manual recovery workflow

Capture a healthy digest before a fault:

```sh
aegis baseline --kubeconfig lab/generated/reader.kubeconfig --actor local-operator > lab/generated/baseline.json
```

Inject only an image change using the separate lab admin credential:

```sh
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo set image deployment/payment-api payment-api=example.invalid/aegis/payment-api:missing
aegis investigate --kubeconfig lab/generated/reader.kubeconfig > lab/generated/incident.json
```

Wait until the current pod reports ErrImagePull/ImagePullBackOff, then investigate again if necessary. Use the returned incident id to create and review a plan:

```sh
aegis plan INCIDENT_ID --baseline lab/generated/baseline.json
```

Review target identity, baseline provenance, before/after image, patch tests, risk, expiry, and the full-plan hash. Within five minutes:

```sh
aegis approve PLAN_ID --review-hash REVIEW_HASH --actor local-operator --purpose execute
read -r AEGIS_APPROVAL_TOKEN
export AEGIS_APPROVAL_TOKEN
aegis execute PLAN_ID --reader-config lab/generated/reader.kubeconfig --executor-config lab/generated/executor.kubeconfig
unset AEGIS_APPROVAL_TOKEN
aegis execution PLAN_ID
```

Paste only the returned approval token at the `read` prompt. `export` is the default approval purpose; its token cannot execute. For export-only review, omit `--purpose execute` and use `aegis export PLAN_ID --kubeconfig lab/generated/reader.kubeconfig`. There is no web execution endpoint.

A verified rollout still needs application checks. For uncertain, executing-after-crash, or verification_failed states, inspect the execution report and reconcile observed cluster/application state before creating a new plan. Never edit stored resourceVersions, remove patch tests, extend expiry, or replay consumed tokens.

## Permissions and cleanup

Reader permits get on the named Deployment and list/get on namespace Pods/ReplicaSets/Events. Executor additionally permits patch on the named Deployment only. Generated tokens last an hour and can be refreshed using `python lab/reader_config.py`; the validation harness refreshes them automatically.

```sh
kubectl --kubeconfig lab/generated/reader.kubeconfig --context kind-aegis -n aegis-demo auth can-i patch deployment/payment-api
kubectl --kubeconfig lab/generated/executor.kubeconfig --context kind-aegis -n aegis-demo auth can-i get secrets
```

Both should answer no and return nonzero status. Real request denials are also asserted by the harness. Stop the dedicated VM to release resources without deleting the lab:

```sh
colima stop aegis
```

To explicitly remove the disposable cluster, run `kind delete cluster --name aegis` with the same Docker host. Deleting it destroys its synthetic ledger volume. Remove ignored `lab/generated/` to discard credentials. Never run cleanup against an unrelated runtime or cluster.
