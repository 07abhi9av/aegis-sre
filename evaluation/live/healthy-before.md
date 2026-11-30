# Aegis incident packet

Incident: `929400ecb14f74f4535fea580f811f81`
Source: **live**
Collected: 2026-11-30T05:32:39.626255+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `9b20a1ffb4e3fb8346e72c4e19284af92f52e96557b358a6cd92a45bd4756082`

## Observed classification: healthy

The observed rollout has its desired available replicas and ready current pods.

## Evidence

- `/deployment/image`: Rollout image: docker.io/library/python:3.13-alpine
- `/deployment/available`: Available 1/1; observed generation 5/5
- `/pods/0`: payment-api-69c8844dc4-t6j6s: ready=True, waiting=None, last termination=None, unschedulable=False, restarts=0

## Next checks

- Confirm service-level success and latency; pod readiness alone does not prove payment correctness.

## Recovery boundary

Rollback candidate: **false**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
