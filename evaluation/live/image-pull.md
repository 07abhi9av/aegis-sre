# Aegis incident packet

Incident: `17c981134f742fa97756b5dd9503dba2`
Source: **live**
Collected: 2026-11-30T05:33:11.103030+00:00
Target: `kind-aegis/aegis-demo/payment-api`
Evidence hash: `5428c19c3b03ae9c9477759b581df8b427f29e5d6f3e22af0998b4f762d38f3d`

## Observed classification: image_pull

Current rollout containers cannot pull their configured image. The registry, credentials, network, and image reference still need investigation.

## Evidence

- `/deployment/image`: Rollout image: example.invalid/aegis/payment-api:missing
- `/deployment/available`: Available 0/1; observed generation 6/6
- `/pods/0`: payment-api-7dd59d745-wk9v6: ready=False, waiting=ErrImagePull, last termination=None, unschedulable=False, restarts=0

## Next checks

- Verify the image exists and is accessible from the cluster.
- Check registry authentication and connectivity without exporting credentials.
- Compare the rollout image with an operator-recorded healthy digest.

## Recovery boundary

Rollback candidate: **true**. A candidate is not authorization. A fresh matching healthy digest, exact-plan review, and a purpose-specific one-time approval are required. Live execution is restricted to the disposable local lab. Pod health does not prove business correctness.

## Reproduce read-only collection

```sh
aegis investigate --kubeconfig YOUR_LAB_READER_CONFIG --deployment payment-api
```

No logs, credentials, event messages, or arbitrary annotation text are included.
