#!/usr/bin/env bash
# Capstone track G: the churn API on a local Kubernetes cluster (kind).
#
#   scripts/k8s-demo.sh            # cluster, images, deploy v2, rolling update to v3 under load,
#                                  # autoscaling up then back down to minReplicas
#   kind delete cluster --name churn   # clean up afterwards
#
# Needs: Docker, kind, kubectl, and the two models exported from the registry:
#   uv run python -m churn.registry export --alias legacy --out models/legacy      # v2
#   uv run python -m churn.registry export --alias champion --out models/champion  # v3
set -euo pipefail
cd "$(dirname "$0")/.."

CLUSTER=churn
LOAD_SECONDS=${LOAD_SECONDS:-240}   # duration of the in-cluster load
LOAD_THREADS=${LOAD_THREADS:-12}

step() { printf '\n== %s  %s\n' "$(date +%H:%M:%S)" "$*"; }

step "1. Cluster"
kind get clusters | grep -qx "$CLUSTER" || kind create cluster --name "$CLUSTER"
kubectl config use-context "kind-$CLUSTER" >/dev/null

step "2. One image per model version (the model is baked in), loaded into kind"
OLD_MODEL=models/legacy
if [ ! -f "$OLD_MODEL/model.joblib" ]; then
  # Fresh clone: the registry has a single version. The rollout still exercises the
  # Deployment, but between two images of the same model.
  echo "no models/legacy: both images get models/champion"; OLD_MODEL=models/champion
fi
docker build -q --build-arg MODEL_DIR="$OLD_MODEL" -t churn-api:v2 . >/dev/null
docker build -q --build-arg MODEL_DIR=models/champion -t churn-api:v3 . >/dev/null
docker tag churn-api:v2 churn-api:local          # the tag the manifests start from
kind load docker-image churn-api:v2 churn-api:v3 churn-api:local --name "$CLUSTER" >/dev/null

step "3. metrics-server (the HPA reads CPU from it; --kubelet-insecure-tls on kind only)"
if ! kubectl get deployment metrics-server -n kube-system >/dev/null 2>&1; then
  kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml >/dev/null
  kubectl patch deployment metrics-server -n kube-system --type=json \
    -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]' >/dev/null
fi
kubectl rollout status deployment/metrics-server -n kube-system --timeout=180s

step "4. Deploy version 2: Deployment, Service, HPA"
kubectl apply -k k8s/ >/dev/null
kubectl rollout status deployment/churn-api --timeout=180s
kubectl get pods -l app=churn-api

step "5. In-cluster load (${LOAD_SECONDS}s, ${LOAD_THREADS} threads) + rolling update v2 -> v3"
kubectl delete pod loadtest --ignore-not-found >/dev/null
kubectl create configmap load --from-file=loadtest/incluster.py --dry-run=client -o yaml | kubectl apply -f - >/dev/null
sed -e "s/\"240\", \"12\"/\"${LOAD_SECONDS}\", \"${LOAD_THREADS}\"/" k8s/loadtest-pod.yaml | kubectl apply -f - >/dev/null
kubectl wait --for=condition=Ready pod/loadtest --timeout=60s >/dev/null
sleep 20                                          # let the load settle on version 2
kubectl set image deployment/churn-api api=churn-api:v3 >/dev/null
kubectl rollout status deployment/churn-api --timeout=300s

step "6. Autoscaling under the same load (HPA: 2..6 replicas, target 70 % CPU)"
while [ "$(kubectl get pod loadtest -o jsonpath='{.status.phase}')" = Running ]; do
  kubectl get hpa churn-api --no-headers | awk -v t="$(date +%H:%M:%S)" '{print t, "cpu", $4, "replicas", $7}'
  sleep 15
done
step "Load result (failed=0 is the goal; answers switch from version 2 to 3)"
kubectl logs loadtest

step "7. Scale down after the load (default stabilization window: 5 minutes)"
until [ "$(kubectl get hpa churn-api -o jsonpath='{.status.currentReplicas}')" = 2 ]; do
  kubectl get hpa churn-api --no-headers | awk -v t="$(date +%H:%M:%S)" '{print t, "cpu", $4, "replicas", $7}'
  sleep 30
done
kubectl get hpa churn-api --no-headers | awk -v t="$(date +%H:%M:%S)" '{print t, "cpu", $4, "replicas", $7}'
step "Done: back to minReplicas"
