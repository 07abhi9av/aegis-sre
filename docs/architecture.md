# Architecture and decisions

## Product contract

Aegis answers three bounded operational questions: what is observably wrong with the current rollout, which collected facts support that conclusion, and can a reviewed recovery action be executed and verified without broad automation privileges?

V1 supports `kind-aegis`, namespace `aegis-demo`, single-container Deployments, at most 100 current pods, and one live recovery action for `payment-api`: return a completely unavailable image-pull rollout to an operator-recorded healthy digest. Other diagnoses support investigation, not automatic remediation. The synthetic payments ledger is a failure laboratory, not a payment processor.

```mermaid
flowchart LR
  K[Explicit reader kubeconfig] --> C[Fixed read-only collection]
  F[Synthetic replay fixtures] --> N[Allowlisted normalization]
  C --> N
  N --> E[Evidence packet and hash]
  E --> D[Deterministic investigation]
  D --> W[Authenticated local workbench]
  D -. minimized optional facts .-> L[Local explanation model]
  E --> P[Policy-bound planner]
  B[Matching healthy image digest] --> P
  P --> A[Review exact plan and approval purpose]
  A --> X[One-time export]
  A --> Q[One-time execution claim]
  Q --> R[Separate scoped CLI credential]
  R --> S[Server dry-run and conditional patch]
  S --> V[Rollout and digest verification]
  V --> H[Independent application invariant checks]
```

The HTTP process has no kubeconfig and no execution endpoint. It can review stored live evidence, replay synthetic incidents, create synthetic proposals, and export approved synthetic artifacts. The CLI is responsible for live collection and planning. The opt-in executor accepts separate reader and writer configurations; there is no implicit upgrade of reader access.

## Evidence contract

Collection reads Deployment, namespace ReplicaSets, namespace Pods, then Deployment again. UID/resourceVersion drift or collection exceeding 30 seconds is refused. ReplicaSets must be controlled by the Deployment UID and match the full pod-template spec, labels excluding `pod-template-hash`, and annotations. Pods must be controlled by those current ReplicaSets, non-terminating, and match the supported container shape. Historical or unrelated failures cannot determine the current diagnosis.

Normalized evidence retains workload identity/version/generation/replica counts, image, current pod identity/readiness/imageID/restarts, phase, and a closed vocabulary of reasons. It discards logs, messages, annotations, and environment values. Full Kubernetes objects transiently enter memory before minimization. The read-only Role permits events for the manual lab runbook; normal Aegis investigation does not collect their free text.

Separate resource reads are not an atomic cluster snapshot. The Deployment re-read catches many races, not every pod transition. Live export and execution revalidate normalized evidence excluding collection time. Server-enforced JSON Patch tests finally bind UID, resourceVersion, container name, and original image.

## Diagnosis and policy

For an unready current container, priority is image-pull reason, previous OOMKilled termination with restarts, CrashLoopBackOff, then Unschedulable placement condition. Mixed causes and incomplete/unsupported evidence produce unknown. A historical OOM on a currently ready pod is not an active incident. These are observed failure classes, not statistically calibrated probabilities or proven application root causes.

A rollback candidate additionally requires no available replicas or ready current pods and enough current pods to account for desired replicas. The healthy baseline must match live/synthetic source, context, namespace, Deployment name/UID and container, be under 24 hours old, and use a distinct SHA-256 image digest. Baseline capture requires a healthy observed rollout and consistent repository-bearing imageIDs. Baselines are local trust inputs, not signed supply-chain attestations or compatibility proofs.

## Durable execution state machine

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> approved_export: exact plan hash + export purpose
  proposed --> approved_execute: exact plan hash + execute purpose
  approved_export --> exported: consume export token
  approved_execute --> executing: atomically consume execution token
  executing --> failed: API rejection / expiry
  executing --> uncertain: transport ambiguity
  executing --> applied: API acknowledged patch
  applied --> verified: observed healthy rollout + exact running digest
  applied --> verification_failed: recovery not verified
  applied --> uncertain: unresolved execution outcome
```

The capability token is random, returned once, and stored only as a SHA-256 hash. SQLite `BEGIN IMMEDIATE` serializes claims across processes. Export tokens cannot execute. Synthetic evidence cannot receive execution approval. After a durable execution claim, a crash leaves `executing`; the token stays consumed. A connection loss after a write produces `uncertain`, with no automatic retry. A new attempt requires manual reconciliation and new evidence/review, not replay of the old capability.

The executor rebuilds the allowed patch from the stored evidence and baseline, compares reader/writer views of the same target, claims approval, performs server dry-run, checks expiry immediately before apply, then submits the conditional patch once. Its Role can patch only the named Deployment. RBAC does not restrict JSON fields: field-level restriction is in the trusted executor code. The executor remains an opt-in disposable-lab tool, not a production access-control service.

Verification polls through read-only collection for the desired available/updated replicas, matching UID, intended digest, and running imageIDs. A timeout becomes verification_failed, not success. Application correctness is an independent boundary. The harness checks that a previously accepted idempotency key returns the same synthetic payment ID and rejects changed payload after rollback across a persistent volume.

## Tradeoffs

| Decision | Benefit | Cost / limit |
|---|---|---|
| Rules before model decisions | Repeatable classifications and explicit uncertainty | Small taxonomy; no deep application diagnosis |
| Separate CLI executor | No cluster write credential in the web service | Not a multi-user privileged control plane |
| Exact evidence/version binding | Rejects stale reviews and recreated targets | Conservative refusals during normal state churn |
| SQLite | Durable claims and history without distributed infrastructure | Local OS user is trusted; no HA or immutable external audit |
| Digest baseline | Stable intended image identity | Does not prove database/schema compatibility or image provenance |
| Browser workbench with plain HTML/CSS/JS | No front-end build dependency, external CDN, or framework stack | Simple single-user workflow |
| Small local lab | Reproducible real faults and business-like invariant | Does not represent fleet-scale traffic or financial correctness |

For GitOps, change the owning Git repository instead of live patching; controllers can overwrite an out-of-band change. There is no universal GitOps detection, automatic PR creation, Prometheus ingestion, alert detection loop, or SLO-monitoring claim in v1. These need measured demand and their own validation.

## Primary references

[Kubernetes API and concurrency](https://kubernetes.io/docs/reference/using-api/api-concepts/), [kubectl JSON Patch](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/), [kind local clusters](https://kind.sigs.k8s.io/docs/user/quick-start/), [Colima](https://github.com/abiosoft/colima), and [Ollama chat API](https://docs.ollama.com/api/chat) inform implementation choices; they do not certify this product.
