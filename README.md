# Aegis SRE

**A local-first Kubernetes incident workbench with evidence-backed investigation and guarded recovery.**

An image rollout leaves a service unavailable. Aegis collects the current rollout's evidence, distinguishes retrieval, crash, OOM, and scheduling symptoms, and refuses unsupported recovery actions. A reviewed, digest-pinned rollback can be exported or executed by a separate, restricted local-lab CLI. The web service never holds a cluster write credential.

The flagship use case is **reviewable infrastructure recovery with evidence and verification**, demonstrated against a small persistent, idempotent synthetic payments ledger. This is not a real payment processor, autonomous production operator, or claim of fintech compliance.

## Try the demo and contribute

Start with the [reproducible browser and CLI demo](docs/demo.md). Offline replay needs no cloud account, Kubernetes cluster or model after installation. See the [contributor guide](CONTRIBUTING.md), [security policy](SECURITY.md) and [proposed roadmap](ROADMAP.md) for ways to help. The [v1.0.0 release](https://github.com/07abhi9av/aegis-sre/releases/tag/v1.0.0) documents the initial bounded scope.

## Start the workbench

Python 3.11+ is required; the recorded Mac run uses Python 3.13.11.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python scripts/run_local.py
```

Open [the workbench](http://127.0.0.1:8000/). Use the private token in `.aegis/api-token` to connect. The token and runtime database are ignored by Git. The current browser tab remembers its session; do not share the token. [The API explorer](http://127.0.0.1:8000/docs) remains available.

The workbench supports scenario investigation, evidence review, saved live incident packets, Markdown incident downloads, exact-change review, explicit synthetic approval, one-time patch export, and action history. Live planning/execution stay in the CLI with dedicated credentials. No cloud account, cluster, model, or API key is needed for offline replay after installation.

```sh
aegis demo
aegis investigate --fixture oom
aegis investigate --fixture mixed-failures
aegis evaluate
```

Replay mode is visibly synthetic. Its `example.invalid` digests are deliberately not deployable. The replay API cannot authorize a live execution.

## Run the real local experiment

Install Docker/kind, or use the free Colima runtime on a Mac. The following creates a dedicated 4 GiB VM without mounting your home directory or changing the active Docker context:

```sh
brew install colima docker kind
colima start aegis --cpus 2 --memory 4 --disk 20 --vm-type vz --mount none --ssh-config=false --activate=false
export DOCKER_HOST="unix://$HOME/.colima/aegis/docker.sock"
sh lab/up.sh
python scripts/validate_live.py
```

Do not run `lab/up.sh` over an existing cluster of the same name. It creates `kind-aegis`, uses only generated lab kubeconfigs, binds the demo service to `127.0.0.1:18080`, and starts a synthetic workload with no external payment calls. The harness injects four real faults, explicitly auto-approves only its disposable workload, checks Kubernetes RBAC and stale/replayed approval rejection, restores the approved image, checks persistent idempotency, and returns the workload to healthy state. It does not ask for human input or represent its automatic approval as human review.

Generated credentials remain under ignored `lab/generated/`. They are short-lived and refreshed by the experiment helper. The lab consumes local CPU, memory, disk, and public image downloads; it does not provision paid cloud. See [the lab guide](lab/README.md) for the manual CLI workflow and cleanup.

## What was actually measured

The committed [local live experiment](evaluation/live/latest.json) records real Kubernetes v1.37.0 observations on an Apple Silicon Mac:

- Image-pull, crash-loop, OOM, and scheduling injections produced the expected observed classes.
- Nine acceptance checks passed, including real reader RBAC denial, stale resourceVersion refusal, purpose-specific approval, rollback verification, replay rejection, and preserved ledger idempotency across recovery.
- The approved rollback's rollout/digest verification took **5.887 seconds** in that experiment. Fault injection through independent application verification took **38.538 seconds**, including harness safety checks. These are one-run automation observations, not production MTTR or human response-time measurements.
- A four-command manual collection runbook returned 84,418 bytes; the normalized Aegis packet was 753 bytes for that state. Both used four resource reads, with an additional initial config inspection in Aegis. Collection times were similar. No claim of fewer network calls or human time saved is made.

The initial failed harness attempt is also [preserved](evaluation/live/attempt-01.json): an incorrect merge patch removed security settings, Kubernetes refused pod creation, and Aegis abstained. Failed attempts are not silently counted as successes.

[The 18-case synthetic development evaluation](evaluation/latest.json) remains a regression test, not an independent accuracy benchmark. The simple phase/status comparator is deliberately limited. [Evaluation design](docs/evaluation.md) separates observed behavior from hypotheses about operator usefulness.

## Safety and engineering decisions

- Investigation uses read-only credentials, explicit lab configuration, TLS-verified loopback endpoints, controller ownership, and full current-template matching. No default or employer kubeconfig is discovered.
- Missing evidence, conflicting failure classes, historical/unrelated pods, and unsupported shapes cannot silently authorize recovery. An observed symptom is not a proven deep root cause.
- Only a fully unavailable image-pull rollout can produce a rollback proposal. The healthy baseline must match source, context, namespace, workload UID, and container, be less than 24 hours old, and contain an immutable digest.
- Approval binds the full reviewed plan, expires within five minutes, and is scoped to `export` or `execute`. Export capabilities cannot execute; synthetic evidence cannot authorize live writes.
- The isolated CLI executor rechecks reader/writer target identity, rebuilds the allowed patch, consumes the token durably before writes, performs server dry-run, checks expiry again, and applies UID/resourceVersion/container/image preconditions. There are no automatic write retries.
- Verification checks desired rollout availability and the approved running digest. The harness separately checks application idempotency. Ambiguous write responses are recorded as `uncertain`, not retried or declared recovered.
- Optional local Ollama prose receives only minimized classification facts and reference paths. It never controls diagnosis, policy, approval, or execution.

## Verify and reproduce

```sh
pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
node --check src/aegis/web/app.js
python -m build
```

GitHub Actions runs unit/API/storage/ledger checks and a separate real kind integration experiment. Integration artifacts include only sanitized evidence, never generated kubeconfigs or tokens. [Validation notes](docs/validation.md) distinguish local results from CI status.

## Scope and tradeoffs

This completed v1 deliberately supports one local cluster, one namespace, single-container Deployments, and one bounded recovery action. It includes 76 automated tests, a real failure laboratory, a browser workbench, portable packaging, locked dependencies, CI, and an auditable experiment record. It does not claim production authorization, two-person identity controls, immutable audit, multi-cluster operations, SLO monitoring, operator-study time savings, or real-model quality.

For GitOps-managed services, change the owning Git repository rather than issuing out-of-band patches. Terraform, Helm, Prometheus/Loki, multi-cluster agents, and RAG are not prerequisites for this product's initial validated job.

[Architecture](docs/architecture.md) · [Threat model](docs/threat-model.md) · [Demo](docs/demo.md) · [Evaluation](docs/evaluation.md) · [Release scope](docs/release-v1.md)
