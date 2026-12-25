#!/usr/bin/env bash
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export NAMESPACE=notifications

require() {
  local tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null || { echo "$tool is required" >&2; exit 1; }
  done
}

tf_output() {
  terraform -chdir="$ROOT/terraform" output -raw "$1"
}

use_cluster() {
  aws eks update-kubeconfig --region "$(tf_output region)" --name "$(tf_output cluster_name)" >/dev/null
}
