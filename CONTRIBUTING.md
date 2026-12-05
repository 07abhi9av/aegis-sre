# Contributing to Aegis SRE

Aegis is a local-first, evidence-driven Kubernetes incident workbench. Contributions that improve reproducibility, conservative diagnosis, and guarded recovery are welcome. Read the [architecture](docs/architecture.md), [threat model](docs/threat-model.md), and [v1 scope](docs/release-v1.md) before changing policy or execution.

## Getting started

Use Python 3.11+ (the recorded experiment and CI use 3.13). From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
node --check src/aegis/web/app.js
aegis demo
aegis evaluate
python -m build
```

The offline demo requires no cluster, cloud account, model or credentials after installation. See [demo instructions](docs/demo.md) and [lab guide](lab/README.md) for live validation; use only a disposable local cluster, not production or employer infrastructure.

## Useful contributions

- Reproducible, sanitized fixtures for missing evidence and ambiguous rollout states.
- Regression tests for approval expiry, identity matching and replay rejection.
- Documentation fixes, accessibility improvements and reproducible installation reports.
- Evaluation methodology improvements that distinguish observed results from hypotheses.

Open an issue describing the problem and expected behavior before substantial changes. For a pull request, explain the change, include tests or reproduction steps, and document any safety or scope implications. Keep changes focused. Do not include real credentials, raw incident dumps, customer data or private cluster identifiers. Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

By contributing, you agree that contributions are distributed under the repository's [MIT license](LICENSE).
