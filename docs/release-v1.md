# V1 release contract

V1 is complete when the following bounded job works: investigate an unavailable single-container local rollout from read-only evidence, review an immutable recovery proposal, explicitly authorize a narrowly scoped rollback, apply it once with server preconditions, verify the actual image/rollout, and independently check the demo workload's recovery invariant.

## Delivered

- Authenticated browser workbench, saved live/synthetic packets, incident reports, explicit synthetic review/approval/export, and action history.
- Ownership/template-aware read-only collection; observed image-pull/OOM/crash/scheduling classes and conservative abstention.
- Matching healthy digest baseline, evidence/plan expiry and hashes, separate export/execute approval purposes, durable one-time claims.
- Separate opt-in lab CLI executor with server dry-run, conditional patch, exact running-digest verification, and explicit failed/uncertain outcomes without automatic retries.
- Persistent synthetic ledger with tested concurrency, idempotency replay, and conflict rejection across actual image rollback.
- 76 automated tests plus real local Kubernetes fault/recovery evidence and a repeatable integration harness.
- Locked dependencies, source/wheel packaging, static front-end assets, CI with a separate real kind job, and scoped RBAC.
- Architecture, tradeoffs, threat model, reproducible demo, failure record, and measured evaluation limits.

## Evidence threshold

Four real fault classes and nine live acceptance checks passed in the recorded Mac experiment. The read-only Role was actually refused mutation/Secret access. An approved live rollback was observed healthy on the intended digest, and the same synthetic idempotency key remained stable after recovery. The web review/export flow was exercised in the actual browser.

This supports a concrete, inspectable infrastructure engineering project. It does not establish employer endorsement, production readiness, fleet scalability, operator time saved, a calibrated diagnostic accuracy percentage, or financial correctness. No responsible implementation can create those results from a development session alone.

## Deliberate boundaries

Single-user local trust; no federated/two-person identity enforcement; no immutable remote audit; no universal GitOps detection; no alert-detection loop/SLO platform; no autonomous LLM action selection; no multi-cluster control plane. Expanding these is a separate product scope, not unfinished code hidden behind the v1 label.
