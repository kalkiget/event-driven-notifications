#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
require curl terraform

count="${1:-500}"
parallel="${2:-20}"
API_URL="$(tf_output api_url)"
API_KEY="$(tf_output api_key)"
export API_URL API_KEY

echo "Sending $count requests, $parallel at a time"
seq "$count" | xargs -P "$parallel" -I{} \
  bash -c 'curl --silent --output /dev/null --write-out "%{http_code}\n" --retry 5 \
    --header "x-api-key: $API_KEY" --header "Content-Type: application/json" \
    --data "{\"channel\":\"email\",\"recipient\":\"user@example.com\",\"message\":\"load test {}\"}" \
    "$API_URL"' |
  sort | uniq -c
