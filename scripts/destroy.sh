#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require aws helm kubectl terraform

use_cluster
kubectl delete scaledobject,triggerauthentication --all --namespace "$NAMESPACE" --ignore-not-found
kubectl delete namespace "$NAMESPACE" --ignore-not-found
helm uninstall keda --namespace keda --ignore-not-found --wait
terraform -chdir="$ROOT/terraform" destroy
