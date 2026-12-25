#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require aws docker git helm kubectl terraform

KEDA_CHART_VERSION="${KEDA_CHART_VERSION:-2.21.2}"
SIMULATED_LATENCY_SECONDS="${SIMULATED_LATENCY_SECONDS:-2}"

[[ -f "$ROOT/terraform/terraform.tfvars" ]] || {
  echo "Copy terraform/terraform.tfvars.example to terraform/terraform.tfvars and edit it first" >&2
  exit 1
}

echo "==> Provisioning AWS resources"
terraform -chdir="$ROOT/terraform" init -input=false
terraform -chdir="$ROOT/terraform" apply

region="$(tf_output region)"
repository="$(tf_output ecr_repository_url)"
revision="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
image="$repository:$revision-$(date +%Y%m%d%H%M%S)"

echo "==> Building and pushing $image"
aws ecr get-login-password --region "$region" |
  docker login --username AWS --password-stdin "${repository%%/*}"
docker build --platform linux/amd64 --tag "$image" "$ROOT/worker"
docker push "$image"

echo "==> Installing KEDA $KEDA_CHART_VERSION"
use_cluster
helm upgrade --install keda keda \
  --repo https://kedacore.github.io/charts \
  --version "$KEDA_CHART_VERSION" \
  --namespace keda \
  --create-namespace \
  --wait \
  --timeout 10m

echo "==> Deploying the worker"
cat >"$ROOT/k8s/overlays/aws/config.env" <<EOF
WORKER_IMAGE=$image
AWS_REGION=$region
QUEUE_URL=$(tf_output queue_url)
DLQ_URL=$(tf_output dlq_url)
TABLE_NAME=$(tf_output table_name)
VISIBILITY_TIMEOUT_SECONDS=$(tf_output visibility_timeout_seconds)
MAX_RECEIVE_COUNT=$(tf_output max_receive_count)
DELIVERY_MODE=$(tf_output delivery_mode)
SES_SENDER=$(tf_output ses_sender)
SIMULATED_LATENCY_SECONDS=$SIMULATED_LATENCY_SECONDS
EOF
kubectl apply -k "$ROOT/k8s/overlays/aws"
kubectl wait --namespace "$NAMESPACE" --for=condition=Ready scaledobject/notification-worker --timeout=120s

echo "==> Ready at $(tf_output api_url)"
