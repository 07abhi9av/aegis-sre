#!/bin/sh
# Optional: creates only a disposable local kind cluster, with a dedicated config.
set -eu
umask 077
cd "$(dirname "$0")/.."
command -v kind >/dev/null
command -v docker >/dev/null
command -v kubectl >/dev/null
command -v python >/dev/null
mkdir -p lab/generated
kind create cluster --name aegis --config lab/kind.yaml --kubeconfig lab/generated/admin.kubeconfig --wait 120s
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis apply -f lab/namespace.yaml
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo create configmap aegis-payment-app --from-file=app.py=lab/app.py --dry-run=client -o yaml | kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis apply -f -
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis apply -f lab/workload.yaml -f lab/reader-rbac.yaml -f lab/executor-rbac.yaml
kubectl --kubeconfig lab/generated/admin.kubeconfig --context kind-aegis -n aegis-demo rollout status deployment/payment-api --timeout=180s
# No raw credentials are printed. Reader token lasts one hour and stays in an ignored file.
python lab/reader_config.py
printf '%s\n' 'Lab created. Use lab/generated/reader.kubeconfig for Aegis reads.'
