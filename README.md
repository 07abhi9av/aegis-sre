# Aegis SRE

**Evidence-first Kubernetes rollout triage with approval-gated remediation proposals.**

A deployment loses all available replicas after an image change. The on-call engineer needs to distinguish image retrieval failures, container crashes, OOM terminations, and placement failures before selecting a recovery action. Aegis assembles a small evidence packet, identifies the observed failure class, and can propose a return to an operator-recorded healthy image digest.

The first slice targets single-container Deployments in a disposable local `kind-aegis` cluster, namespace `aegis-demo`. This is an engineering prototype for a control pattern relevant to fintech infrastructure; it is not a payment system or a production incident platform.

## Try it without Kubernetes

Requires Python 3.11+; Python 3.13 was used for the recorded local run. No cloud account, Docker, API key, or model is needed. The initial installation downloads Python packages; replay itself needs no network.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
aegis demo
aegis investigate --fixture oom
aegis evaluate
pytest -q
```

`aegis demo` investigates a synthetic image-pull incident, demonstrates rejection before approval, auto-approves **only this synthetic demonstration**, exports a guarded JSON Patch, and demonstrates that its approval token cannot be reused. It never contacts a cluster. It does not execute a rollback or claim recovery. The synthetic digest uses `example.invalid` and is deliberately not a deployable image.

## What is implemented

- Deterministic investigation using Deployment → ReplicaSet → Pod ownership and current pod-template identity. Old or unrelated pods cannot determine the current incident.
- Evidence references, explicit uncertainty, and abstention for incomplete or unsupported situations. An image-pull symptom does not prove a missing image tag; an OOM termination does not prove a memory leak.
- Read-only live collection through fixed `kubectl get` operations, an explicit dedicated kubeconfig, and a TLS-verified loopback API endpoint. No logs, Secrets, ConfigMaps, environment values, or event messages are persisted. Raw object responses exist temporarily in collector memory.
- One narrowly permitted remediation proposal: fully unavailable image-pull rollout → operator-recorded healthy immutable digest, matching context, namespace, Deployment UID, and container.
- A full-plan review hash, five-minute approval/evidence validity, one-time hashed approval tokens, transactional SQLite history, and evidence-change rejection at export. The patch tests UID, resourceVersion, container name, and current image before replacement.
- A local FastAPI replay API with bearer authentication. Live collection is CLI-only; there is no cluster mutation endpoint.
- Optional local Ollama explanation. It receives only the rule result and allowed evidence-reference paths. It cannot change diagnosis, policy, approvals, or patches.

## Local API

From the repository root, start the API with a private token saved automatically in the ignored `.aegis/api-token` file:

```sh
.venv/bin/python scripts/run_local.py
```

The server stays in the foreground; stop it with Ctrl-C. Open the local API explorer below, click **Authorize**, and paste the token from that file. To supply your own token instead:

```sh
export AEGIS_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
aegis serve
```

Open [the local API explorer](http://127.0.0.1:8000/docs), use **Authorize** with the token, then try `POST /incidents` with `{"fixture":"bad-image"}`. The replay API accepts named synthetic fixtures, not uploaded arbitrary files or cluster commands. See [the complete reproducible demo](docs/demo.md) for review and export steps.

For an already installed local model:

```sh
aegis investigate --fixture bad-image --explain-model YOUR_LOCAL_MODEL
```

No model is downloaded or contacted by default. Keep Ollama in local-only mode with a local model; Aegis does not control an independently configured Ollama daemon's upstream behavior. Generated prose is explicitly untrusted. Provider failures fall back to the deterministic result. No real-model quality claim is made.

## Evaluation and limits

[Recorded results](evaluation/latest.json) come from running `aegis evaluate` on 18 hand-authored synthetic development cases. [Acceptance criteria and evaluation design](docs/evaluation.md) distinguish classification consistency, policy checks, and production impact. The comparator is a simple phase/status heuristic; it is not a human SRE benchmark. These cases are not an independent holdout.

The repository also contains an optional [kind lab](lab/README.md), scoped read-only RBAC, unit and API workflow tests, and CI configuration. The initial host had no Docker or kind, so **no real Kubernetes failure injection, live rollback, MTTD, MTTR, service availability, or LLM-quality measurement is reported**. See [validation](docs/validation.md) for the exact checks performed.

## Design and next steps

[Architecture and tradeoffs](docs/architecture.md) · [Threat model](docs/threat-model.md) · [Demo](docs/demo.md) · [Evaluation](docs/evaluation.md)

The next useful milestone is an independently reproduced kind run with real registry failure injection and read-only RBAC denial checks, followed by an operator trial measuring investigation effort. Only after that should a separate executor or GitOps pull-request adapter be considered. Helm packaging, Terraform, multi-cluster support, Prometheus ingestion, and an autonomous agent loop are intentionally deferred until a measured requirement justifies them.
