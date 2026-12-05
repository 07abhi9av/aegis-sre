# Roadmap

This is a proposed direction, not a commitment to delivery dates. Aegis SRE v1 targets a single local cluster, single namespace and single-container Deployment with one narrowly scoped rollback action. See the [release scope](docs/release-v1.md) for what is already delivered.

## Near term: usability and reproducibility

- Improve onboarding and capture sanitized browser demo screenshots.
- Invite independent reproduction of the offline and disposable kind experiments.
- Add regression fixtures for missing, stale and conflicting evidence.
- Improve error messages, accessibility and contributor guidance.

## Next: evaluation and safety

- Evaluate diagnosis and abstention with independently authored fixtures.
- Document comparisons with existing Kubernetes runbooks without claiming operator time savings absent evidence.
- Explore additional recovery proposal types only with explicit policy, dedicated tests, and guarded execution.
- Improve packaging and security review practices.

## Beyond v1: research, not supported features

Multi-cluster operations, GitOps integrations, independent approver identity and immutable remote audit require separate threat models and design review. They are not current capabilities or production-readiness claims.

Community feedback, especially sanitized reproducible issues and evaluation contributions, will help prioritize this work.
