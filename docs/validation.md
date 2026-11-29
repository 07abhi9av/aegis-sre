# Recorded local validation

The first implementation was run on macOS 15.8, Apple Silicon, using Python 3.13.11. An initial workspace check found Python 3.9 as the system default and an installed Homebrew Python 3.13; the project uses the latter. kubectl and Helm were present. Docker and kind were absent. No employer kubeconfig, incident data, cloud account, or paid model was used.

## Executed checks

| Check | Observed result |
|---|---|
| Fresh repository `.venv` from `requirements.lock`, editable project install | Passed |
| `pytest -q` | 56 passed, without warnings |
| `ruff check src tests` | Passed |
| `ruff format --check src tests` | Passed |
| `python -m pip check` | No broken requirements |
| `python -m compileall -q src lab/reader_config.py` | Passed |
| `sh -n lab/up.sh` | Passed; syntax only, no lab created |
| YAML parsing of three lab manifests and CI workflow | Passed; syntax only, not Kubernetes admission validation |
| `python -m build` | Source distribution and wheel built successfully |
| Install built wheel into separate target, isolated import | All 18 fixtures loaded; bad-image case classified as image_pull without source-tree import |
| Actual Uvicorn subprocess on loopback with HTTP client | Health/docs reachable; bearer required; incident → proposal → approval → export worked; unapproved/replayed exports refused |
| `aegis demo` | Synthetic incident classified, approval gate and replay rejection demonstrated, patch exported, recovery explicitly not executed |
| `aegis evaluate` | 18/18 authored labels matched; comparator 10/18; seven abstentions; zero disallowed or missed candidate flags |

The saved [evaluation](../evaluation/latest.json), [demo output](../evaluation/demo.json), and [HTTP smoke observations](../evaluation/http-smoke.json) are actual local outputs. Runtime ids, evidence hashes, timestamps, expiry, and timings vary between runs. The committed demo plan is a historical synthetic artifact, not a current approval or a deployable image.

## Checks not performed

- No Docker/kind cluster creation, Kubernetes failure injection, real RBAC enforcement, or live rollback/recovery. Collector command behavior was tested at the subprocess boundary with synthetic responses.
- No real Ollama inference or model-quality evaluation. The optional provider adapter was tested using mocked HTTP responses, malformed outputs, unknown citations, and a timeout.
- No load test, fleet-scale test, independent security audit, operator study, or measured MTTD/MTTR/business availability.

This is a runnable local vertical slice with documented boundaries, not a production-readiness claim. The next validation target is the optional [kind experiment](../lab/README.md) on a host with its prerequisites.

## GitHub publication follow-up — November 30, 2026

The repository was published privately to `07abhi9av/aegis-sre`. The [first hosted CI run](https://github.com/07abhi9av/aegis-sre/actions/runs/46297294060) passed on Ubuntu with Python 3.13, including dependency installation, lint/format checks, all 56 tests, the CLI demo, and evaluation. It flagged deprecated Node 20 action runtimes. The workflow was then updated to verified official Node 24 action releases, pinned to immutable commit SHAs. Subsequent run status is available in the repository's Actions tab.

The local API was also started using `scripts/run_local.py`, verified over authenticated loopback HTTP, and the synthetic CLI demo was executed again. The generated API token and runtime data stay under the ignored `.aegis/` directory. No live Kubernetes or real-model inference claim is added by this publication check.
