# Aegis incident packet

Incident: `db8dc251794ad1d7717f51f7df149d5a`
Source: **live**
Collected: 2026-11-30T05:34:32.617331+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `5c6fafe7268dc90a3d81cf9e406ebb028e668ce576d0d2922083e68fe226c73d`

## Observed classification: oom

Unready current containers report a previous OOMKilled termination; memory exhaustion is observed, but its underlying cause is unproven.

## Evidence

- `/deployment/image`: Rollout image: docker.io/library/python@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e
- `/deployment/available`: Available 0/1; observed generation 11/11
- `/pods/0`: payment-api-7b67885d97-kknr7: ready=False, waiting=None, last termination=OOMKilled, unschedulable=False, restarts=1

## Next checks

- Inspect memory limits and usage history.
- Determine whether workload growth or a release regression caused the OOM; do not blindly raise limits.

## Recovery boundary

Rollback candidate: **false**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
