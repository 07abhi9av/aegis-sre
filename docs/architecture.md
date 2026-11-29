# Architecture and decisions

## Product boundary

The user is an on-call infrastructure engineer investigating a failed rollout, especially where operational changes need review and traceability. The job is to answer: **what is observably wrong with this rollout, what evidence supports that statement, and can a bounded recovery proposal be reviewed safely?**

Initial scope: one Deployment, one namespace, one local cluster, at most 100 current pods, single main container, no init containers. Multiple containers, missing current pods/status, unobserved generations, contradictory status, and mixed failure classes cause abstention. Healthy means only the Kubernetes rollout checks passed; it does not mean business transactions are correct.

## Data flow

```mermaid
flowchart LR
  F[Synthetic Kubernetes-shaped fixtures] --> N[Allowlisted normalization]
  K[Explicit local kubeconfig] --> C[Read-only kubectl collector]
  C --> N
  N --> E[Typed snapshot + evidence hash]
  E --> D[Deterministic investigation]
  D --> R[Evidence-backed classification]
  D -. optional facts only .-> L[Local Ollama explanation]
  E --> P[Policy-bound planner]
  B[Operator-recorded healthy digest] --> P
  P --> V[Review exact plan + risks]
  V --> A[Short-lived one-time approval]
  A --> X[Export JSON Patch proposal]
  S[(Local SQLite history)] --- E
  S --- A
```

The final arrow ends at an artifact. There is no executor. Live reads use the CLI; the HTTP API exposes synthetic replay only. This avoids giving a network-facing endpoint access to a kubeconfig.

## Evidence contract

The collector reads a Deployment, namespace ReplicaSets, namespace Pods, then re-reads the Deployment. It rejects UID/resourceVersion drift or a collection duration above 30 seconds. Current ReplicaSets must be controlled by the Deployment UID and match the full pod-template spec, labels (excluding controller-generated `pod-template-hash`), and annotations. Current pods must be controlled by those ReplicaSets, not terminating, and match the supported container identity/image.

Normalization retains deployment identity/version/generation/replica counts, current container image, pod identity/phase/readiness/imageID/restarts, and a closed vocabulary of reasons. It discards logs, event messages, annotations, environment values, and arbitrary text. Whole Kubernetes objects are retrieved temporarily; this is data minimization after collection, not a guarantee that credentials never enter process memory. Namespace/name/UID/image references remain potentially sensitive metadata. The lab restriction is part of the boundary.

Kubernetes does not provide an atomic snapshot across these separate resources. Deployment re-read catches many rollout races, not every pod transition. Export recollects live evidence and compares all normalized fields except collection time. The patch additionally includes server-enforced JSON Patch tests. These are conservative controls; a future executor still needs its own revalidation, authorization, rollout verification, and failure handling.

## Classification and proposal policy

For each unready current pod: image-pull waiting reason first; then last OOMKilled termination with restarts; then CrashLoopBackOff; then an Unschedulable condition. Other states are unknown. Different observed failure classes lead to unknown. Historical OOMs on currently ready pods do not trigger an incident.

A proposal requires complete evidence, observed deployment generation, desired replicas above zero, no available replicas or ready current pods, enough current pods to account for desired replicas, and image-pull failures only. A baseline must match cluster, namespace, Deployment name/UID, and container; it must be less than 24 hours old and use a SHA-256 digest distinct from the failing image. Capturing a baseline requires a healthy observed rollout and consistent digest-bearing pod imageIDs. The operator still reviews compatibility and may supply a reviewed baseline file. The file is a local trust input, not a signed provenance statement.

Each plan retains its baseline, evidence hash, expiry, patch, risks, and verification checklist. Approval requires a SHA-256 hash of the full canonical plan. A random capability token is returned once and stored only as a hash. SQLite `BEGIN IMMEDIATE` serializes approval and export; only one export can consume a token. Live export recollects evidence. Fixture export validates against the stored synthetic packet. Successful events are recorded in the same transaction as the corresponding state transition.

Export is a permission to obtain the artifact, not a Kubernetes authorization boundary. An exported patch can be copied. Its application is outside this product version; UID/resourceVersion/current-image tests are the final technical preconditions embedded in the artifact. Expiry is enforced at export, not enforceable by Kubernetes from a JSON file. A dedicated future executor would need to enforce expiry at apply time.

## Tradeoffs

| Decision | Benefit | Cost / deferred work |
|---|---|---|
| Rules before LLM planning | Reproducible outputs, visible failure modes, offline operation | Limited failure taxonomy; does not infer deep application causes |
| CLI kubectl adapter | Familiar local auth and easy command auditing | Subprocess overhead, whole-object reads, no shared atomic resource snapshot |
| Local SQLite | Durable workflow and atomic token consumption without a service stack | Single-user filesystem trust, no immutable remote audit or HA |
| Export-only remediation | Useful review artifact without a write credential in Aegis | Recovery remains an explicit operator/GitOps action |
| Immutable baseline digest | Stable candidate image identity | Does not prove schema compatibility, supply-chain trust, or business correctness |
| Current-template filtering | Avoids misleading old-rollout evidence | Admission-mutated/unsupported shapes may require manual investigation |
| No Terraform or Helm initially | No cloud spend or packaging overhead before utility is shown | Not yet a fleet-installable service |

## GitOps and observability

For a GitOps-managed service, restore the reviewed desired image in the owning Git repository and follow its approval workflow. An out-of-band Deployment patch can be reconciled away. This version explains that constraint in every plan; it does not open a PR or detect every GitOps controller.

No live metrics store, alert ingestion, SLO dashboard, or background monitoring is claimed. Kubernetes state supplies an on-demand investigation packet. Application success/latency and payment correctness remain explicit verification requirements. Prometheus/Alertmanager integration should follow a measured need rather than becoming a prerequisite for the first demo.

## Source references

- [Kubernetes pod debugging](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/) for workload status investigation.
- [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/) for resource identity, versions, and concurrency semantics.
- [kubectl JSON Patch](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/) for the exported patch format.
- [Ollama chat API](https://docs.ollama.com/api/chat) for local non-streaming structured explanation responses.

These references inform the implementation; they do not certify its safety or production readiness.
