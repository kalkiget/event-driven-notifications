#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require aws terraform

aws sqs start-message-move-task \
  --region "$(tf_output region)" \
  --source-arn "$(tf_output dlq_arn)" \
  --destination-arn "$(tf_output queue_arn)" \
  --max-number-of-messages-per-second "${1:-10}"
