# Aegis incident packet

Incident: `f54ab7e9778d6fdf6b89da23dd8fe157`
Source: **live**
Collected: 2026-11-30T05:35:10.655779+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `4ba024427724cf2e7314b8b39f14f9dea52b2f698e123429789e163527eafdd0`

## Observed classification: scheduling

Current pods report PodScheduled=False with reason Unschedulable. Placement constraints or capacity require investigation.

## Evidence

- `/deployment/image`: Rollout image: docker.io/library/python@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e
- `/deployment/available`: Available 0/1; observed generation 13/13
- `/pods/0`: payment-api-5d79bd9cdd-bk84q: ready=False, waiting=None, last termination=None, unschedulable=True, restarts=0

## Next checks

- Review node capacity, quotas, affinity, and taints.

## Recovery boundary

Rollback candidate: **false**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
