# Reproducible demo

Run commands from the repository root after the README installation. Offline replay needs no kubectl, cluster, model, credentials, or cloud resources.

## Browser workbench

Open `http://127.0.0.1:8000/`, connect with the local token, choose **bad image**, and select **Investigate scenario**. Read the observations, choose **Review rollback proposal**, inspect the patch and compatibility risk, check the explicit review acknowledgment, approve the synthetic export, and download it. The capability is consumed after one export. Choose **mixed failures** to see abstention and no permitted proposal.

Real lab packets collected through the CLI appear in the same workbench, clearly labeled **Live Kubernetes lab evidence**. They support evidence inspection and Markdown download; live planning/approval/execution remain in the isolated CLI. No server endpoint loads the executor credential.

## 1. See the offline slice

```sh
aegis demo
```

Expected behavior: `cause` is `image_pull`, `unapproved_export_blocked` and `approval_replay_blocked` are true, mode is synthetic-only, and recovery says `NOT EXECUTED`. The proposed patch has four `test` operations and one image `replace` operation. Its target digest is deliberately synthetic.

Compare adjacent diagnoses:

```sh
aegis investigate --fixture oom
aegis investigate --fixture unschedulable
aegis investigate --fixture mixed-failures
aegis investigate --fixture old-rollout-noise
```

Expected causes: `oom`, `scheduling`, `unknown`, `healthy`. None is eligible for a rollback proposal. These are observations, not proofs of deep root cause.

## 2. Review and approve manually

The following Python client demonstrates the HTTP review boundary with an explicit pause. Start the API as described in the README in one terminal; keep `AEGIS_API_TOKEN` available in the client terminal. No live cluster is involved. Run within five minutes of creating the incident.

```python
import os
import httpx
from aegis.fixtures import load_case
from aegis.planner import capture_baseline

with httpx.Client(
    base_url="http://127.0.0.1:8000",
    headers={"Authorization": f"Bearer {os.environ['AEGIS_API_TOKEN']}"},
) as client:
    response = client.post("/incidents", json={"fixture": "bad-image"})
    response.raise_for_status()
    incident = response.json()
    print(incident["diagnosis"])
    baseline = capture_baseline(load_case("healthy"), "local-reviewer")
    response = client.post(
        f"/incidents/{incident['id']}/plans",
        json=baseline.model_dump(mode="json"),
    )
    response.raise_for_status()
    proposal = response.json()
    print(proposal)  # Review target, evidence hash, baseline, image change, and risk.
    if input("Type APPROVE to export this synthetic proposal: ") != "APPROVE":
        raise SystemExit("No approval issued")
    pid = proposal["plan"]["id"]
    response = client.post(f"/plans/{pid}/approve", json={
        "actor": "local-reviewer", "review_hash": proposal["review_hash"]
    })
    response.raise_for_status()
    approval = response.json()["approval_token"]
    response = client.post(f"/plans/{pid}/export", json={"token": approval})
    response.raise_for_status()
    print(response.json())
    # The second export must return 409: the token was consumed.
    assert client.post(f"/plans/{pid}/export", json={"token": approval}).status_code == 409
```

The token is a local capability, not proof of a distinct approver identity. The API persists only successful workflow transitions. `aegis audit` reads the same default SQLite history.

## 3. Reproduce evaluation

```sh
aegis evaluate > evaluation/latest.json
pytest -q
ruff check src tests
ruff format --check src tests
```

Interpret counts using [the evaluation design](evaluation.md). Do not convert synthetic classifier matches into a claim of production accuracy or an MTTR reduction.

## 4. Optional local model

With an already installed local Ollama daemon and local model:

```sh
aegis investigate --fixture bad-image --explain-model YOUR_LOCAL_MODEL
```

Only the deterministic result, certainty, candidate flag, and allowed reference paths go to `127.0.0.1:11434`. No raw names, images, logs, annotations, or event messages go in the prompt. Model output is optional untrusted prose. Invalid output, unknown citations, unavailable provider, and timeouts return `status: unavailable` while preserving the diagnosis. An unavailable model is not an investigation failure.

## 5. Optional real Kubernetes

Follow [the kind lab](../lab/README.md). The real local experiment has now been executed; [its evidence](../evaluation/live/latest.json) records four fault classes, scoped approval/refusal checks, actual rollback and independent ledger verification. Never substitute an employer or production kubeconfig.

## Troubleshooting

- Python 3.9 is insufficient. Use an installed Python 3.11+ interpreter explicitly.
- `Plan expired` / `Evidence is stale`: re-investigate, create a new plan, review, approve again. Do not change stored expiry or resourceVersion to bypass checks.
- `Deployment changed during collection`: retry once the rollout state stabilizes. Frequent status updates may cause conservative refusals.
- `Expected ... digest`: the runtime may expose only an image config ID. Aegis refuses to treat that as a pullable baseline; obtain and review the correct repository digest independently.
- `Only a TLS-verified loopback ...`: the collector intentionally refuses remote endpoints, DNS hostnames, tunnels with non-loopback targets in config, or disabled TLS verification. Use the dedicated kind configuration.
- `Invalid input`: unsupported/malformed Kubernetes evidence is not a health result. Inspect the local lab without publishing credentials or raw dumps.
