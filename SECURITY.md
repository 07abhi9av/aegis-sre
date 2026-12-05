# Security policy

## Scope

Aegis SRE v1 is a single-user local workbench for a disposable Kubernetes lab. It is not authorized for production recovery, multi-tenant operation or financial processing. Read the [threat model](docs/threat-model.md) for trust assumptions, controls and residual risks.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting feature in the repository Security tab if it is enabled. If unavailable, contact the maintainer privately and ask for a secure reporting channel before providing details. Do not post exploit details, secrets, kubeconfigs or raw incident evidence in public issues.

Include the affected version or commit, a minimal sanitized reproduction, expected and observed behavior, security impact, and any suggested mitigation. Please allow time to investigate before public disclosure. No guaranteed response or remediation SLA is offered.

## Safe testing

Test only your own disposable local lab. Never use employer or production credentials. Keep generated tokens, kubeconfigs and runtime databases out of Git; use synthetic workloads and sanitized fixtures. Optional model output is untrusted and cannot authorize actions.

Security fixes should preserve the v1 read-only investigation boundary, separate restricted execution credentials, explicit approval, expiry, one-time consumption and verification. Do not bypass safeguards to simplify testing.

See [validation notes](docs/validation.md) and [release scope](docs/release-v1.md) for the currently documented evidence and limitations.
