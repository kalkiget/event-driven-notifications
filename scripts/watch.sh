#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require aws kubectl terraform

region="$(tf_output region)"
queue_url="$(tf_output queue_url)"
dlq_url="$(tf_output dlq_url)"
use_cluster

depth() {
  aws sqs get-queue-attributes --region "$region" --queue-url "$1" --output text \
    --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
    --query 'Attributes.[ApproximateNumberOfMessages,ApproximateNumberOfMessagesNotVisible]'
}

printf '%-10s %8s %10s %6s %8s %7s\n' TIME WAITING IN_FLIGHT DLQ DESIRED READY
while true; do
  read -r waiting in_flight <<<"$(depth "$queue_url")"
  read -r dead _ <<<"$(depth "$dlq_url")"
  IFS=, read -r desired ready <<<"$(kubectl get deployment notification-worker \
    --namespace "$NAMESPACE" -o jsonpath='{.spec.replicas},{.status.readyReplicas}')"
  printf '%-10s %8s %10s %6s %8s %7s\n' \
    "$(date +%T)" "$waiting" "$in_flight" "$dead" "$desired" "${ready:-0}"
  sleep 5
done
