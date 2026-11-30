# Acceptance criteria and evaluation design

## Concrete problem

An on-call engineer needs a trustworthy packet about the current failed rollout, a bounded proposed action, and proof of what happened after an approved change. A misleading historical OOM, unrelated failed pod, stale version, or ambiguous write response must not silently cause a second change.

The value hypothesis is less investigation/review effort and fewer unsupported changes. V1 establishes real mechanism behavior and reproducibility. It does not claim to have established human time savings, a production MTTR reduction, or fleet-wide diagnostic accuracy.

## V1 acceptance criteria

| Criterion | Required behavior | Actual verification |
|---|---|---|
| Local usability | Browser incident/evidence/review/export workflow and CLI replay | Actual browser flow, API and CLI tests |
| Evidence fidelity | Ownership/template filtering; evidence references resolve | Fixture/noise/reference tests and actual live packet collection |
| Supported observations | Image-pull, crash-loop, OOM, scheduling and healthy observed correctly | 18 synthetic cases plus four real kind fault classes and healthy snapshots |
| Abstention | Incomplete, conflicting, unsupported observations cannot authorize recovery | Synthetic cases and real admission-refused harness attempt |
| Least-privilege investigation | Reader cannot mutate the target or read Secrets | Actual forbidden requests, not only can-i output |
| Proposal policy | Only fully unavailable image-pull rollout with a matching recent healthy digest | Planner and negative real-fault tests |
| Review binding | Full plan hash, evidence identity/version, baseline matching and TTL | Unit tests and actual resourceVersion drift refusal |
| Purpose isolation | Export tokens cannot execute; synthetic evidence cannot authorize live writes | Unit/API tests and real export-token execution refusal |
| One-time execution | Exactly one concurrent claim; consumed token cannot replay | SQLite concurrency tests and real execution replay refusal |
| Write failure semantics | Reject before apply; ambiguous reply is uncertain; crashes do not restore token | Mocked boundary tests; real conditional patch exercised |
| Recovery | Actual approved image, rollout availability and running digest verified | Real local rollback observed by reader credential |
| Independent service invariant | Idempotent result survives recovery; changed payload rejected | Persistent local ledger before/after rollback plus concurrent ledger unit tests |
| Optional LLM containment | No free text or write authority; malformed/unknown references/timeouts fall back | Mocked provider tests; no real-model quality claim |
| Reproducibility | Locked install, tests/lint, packaged fixtures/UI, repeated kind experiment | Local checks, artifact inspection, and supplied CI integration job |

## Three evidence layers

**Synthetic regression.** `aegis evaluate` runs 18 hand-authored development cases. Aegis matches 18 labels; the first-pod phase/status comparator matches 10. Both share normalized current-rollout evidence, so this does not independently measure collector improvements. Seven unknown results are intentional abstentions. The cases are neither independent holdout nor production samples. Candidate flags are checked separately from complete planner/executor preconditions.

**Real local fault experiment.** `python scripts/validate_live.py` executes against real Kubernetes, with four intentionally injected failure mechanisms and a synthetic service. The report includes tool versions, expected/observed classifications, nine refusal/recovery acceptance checks, actual executor verification, application invariant checks and timings. The harness explicitly auto-approves its disposable workload; it does not represent automatic approval as human review. One completed local run per fault is recorded, alongside an earlier failed harness attempt. These are observations, not statistical confidence bounds.

**Manual collection runbook comparison.** The harness issues four read-only commands: Deployment, ReplicaSets, Pods and Events as JSON. It records elapsed collection time and raw bytes. Aegis performs four resource reads including its Deployment re-read, plus initial configuration inspection; it emits a small normalized packet. Raw payload size includes accumulated lab event history, including failed injection attempts. The observed collection times are similar. This comparison measures assembly/data presentation, not expert diagnosis, completeness of all required troubleshooting information, or human time saved.

## Reproduce without hand-editing results

```sh
aegis evaluate > evaluation/latest.json
pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
python scripts/validate_live.py
```

Use the [lab setup](../lab/README.md) before the final command. Results overwrite latest files, so retain/review prior runs when comparing changes. Generated kubeconfigs and tokens must never be copied into artifacts. Artifact timestamps, ids, versions and timing observations vary.

Synthetic classifier timings exclude collection, storage, review, LLM and recovery. Live executor elapsed time measures patch/digest-rollout verification. Failure-to-application time includes fault injection, the harness's refusal checks, plan/approval, rollback and an independent synthetic application check. Neither is production MTTR; there is no alert-detection loop, so MTTD is unmeasured.

## Remaining empirical limits

An independent operator study, blinded cases, multi-cluster/fleet-scale trials, production traffic, image supply-chain validation, and actual local-model factuality/cost evaluation have not been performed. A counterbalanced human study should compare Aegis with a written kubectl runbook, record time to correct diagnosis, wrong actions, abstention, and review effort. That would test the usefulness hypothesis; it cannot be replaced by more synthetic tests.
