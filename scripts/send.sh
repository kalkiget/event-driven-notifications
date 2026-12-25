#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require curl jq terraform

recipient="${1:-user@example.com}"
message="${2:-Hello from the queue}"
channel=email
[[ "$recipient" == +* ]] && channel=sms

jq -n --arg channel "$channel" --arg recipient "$recipient" --arg message "$message" \
  '{channel: $channel, recipient: $recipient, message: $message}' |
  curl --silent --show-error --write-out '\nHTTP %{http_code}\n' \
    --header "x-api-key: $(tf_output api_key)" \
    --header "Content-Type: application/json" \
    --data @- "$(tf_output api_url)"
