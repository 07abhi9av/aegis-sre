# Aegis incident packet

Incident: `f47071b4a8d0613ca16f332496a64be7`
Source: **live**
Collected: 2026-11-30T05:33:18.610758+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `bf2314df7a0ee1034cc01a2f5b0b92bfc1944adf986955014e18ba2814b005b8`

## Observed classification: healthy

The observed rollout has its desired available replicas and ready current pods.

## Evidence

- `/deployment/image`: Rollout image: docker.io/library/python@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e
- `/deployment/available`: Available 1/1; observed generation 8/8
- `/pods/0`: payment-api-55f469dcb8-458bv: ready=True, waiting=None, last termination=None, unschedulable=False, restarts=0

## Next checks

- Confirm service-level success and latency; pod readiness alone does not prove payment correctness.

## Recovery boundary

Rollback candidate: **false**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
