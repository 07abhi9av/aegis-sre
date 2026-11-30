# Aegis incident packet

Incident: `63760d35314c580faedfbc385dc6ffb7`
Source: **live**
Collected: 2026-11-30T05:33:53.256835+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `c7e81e34bf6e41adf0410c0b8d6e44e53fce73d1be660c0802d42ea3cefed562`

## Observed classification: crash_loop

Current containers are repeatedly failing. Exit diagnostics are needed before choosing a remediation.

## Evidence

- `/deployment/image`: Rollout image: docker.io/library/python@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e
- `/deployment/available`: Available 0/1; observed generation 9/9
- `/pods/0`: payment-api-6f575b5598-xx4n9: ready=False, waiting=CrashLoopBackOff, last termination=Other, unschedulable=False, restarts=1

## Next checks

- Review sanitized application exit diagnostics locally.
- Check configuration and dependency health.

## Recovery boundary

Rollback candidate: **false**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
