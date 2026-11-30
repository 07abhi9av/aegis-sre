# Recorded validation

## V1 local checks — November 30, 2026

Host: Apple Silicon, macOS 15.8, Python 3.13.11. The system initially lacked Docker/kind; the v1 work installed official Homebrew Docker, kind v0.33.0, Lima and Colima, then created a dedicated 2-CPU/4-GiB local VM with no home mount and a disposable kind cluster running Kubernetes v1.37.0. The active Docker context was not changed. No employer configuration/data, paid cloud or paid model was used.

| Executed check | Observed result |
|---|---|
| Unit/API/storage/execution/ledger suite | 76 tests passed without warnings |
| Ruff lint and formatting, JavaScript syntax | Passed |
| Synthetic regression | 18/18 authored labels; simple comparator 10/18; seven abstentions |
| Real current-rollout collection | Healthy Deployment and running digest observed with reader credential |
| Actual reader patch and Secret request | Both refused by Kubernetes RBAC |
| Actual image-pull/crash/OOM/scheduling injection | Expected classes observed; unsupported recovery proposals refused |
| Actual execution approval gates | Unapproved, wrong-purpose export capability, stale resourceVersion and consumed capability refused |
| Actual rollback | Conditional patch accepted; desired rollout and approved running digest verified |
| Independent demo service check | Same idempotency key/result persisted across rollback; conflicting amount refused |
| Actual browser workbench | Connected with existing local sign-in; investigated, reviewed, explicitly approved and downloaded one synthetic guarded patch |
| Packaging | Source distribution/wheel include fixtures and browser assets; installation checked independently |

The [live report](../evaluation/live/latest.json), individual normalized packets and Markdown reports contain actual observations. The completed run recorded 5.887 seconds from executor start to rollout/digest verification and 38.538 seconds from injection to the harness's independent application check, including deliberate refusal checks. These are single-run automated-lab observations, not human time savings or production MTTR.

The first two harness attempts used a faulty JSON merge patch that removed container security settings. Pod Security admission refused new pods; Aegis returned unknown rather than authorizing recovery. The [first failed-attempt packet](../evaluation/live/attempt-01.json) is retained. Fault injection was corrected to strategic merge. Short-lived lab credentials were refreshed after the host clock advanced. Failed attempts were not rewritten as successful observations.

## CI and provenance

The project is in the private [07abhi9av/aegis-sre repository](https://github.com/07abhi9av/aegis-sre). The initial 56-test slice passed GitHub CI; v1 expands it to 76 tests and adds a separate real kind job. Official checkout/setup/upload actions are pinned to verified immutable release commits. [Current Actions status](https://github.com/07abhi9av/aegis-sre/actions) is the authority for a particular pushed revision. Sanitized kind evidence is retained as a seven-day CI artifact; generated credential paths are excluded.

The [synthetic evaluation](../evaluation/latest.json), [offline demo](../evaluation/demo.json), and earlier [HTTP smoke observations](../evaluation/http-smoke.json) remain reproducible. Runtime ids, hashes, timestamps, expiry and timings vary. Saved proposals are historical evidence, not current approval capabilities.

## Not measured

No production access, load/fleet trial, independently authenticated approval, immutable audit service, external security certification, operator study, production MTTD/MTTR, or real-model quality benchmark is claimed. The synthetic ledger checks one application invariant; they do not establish general financial correctness or compliance.
