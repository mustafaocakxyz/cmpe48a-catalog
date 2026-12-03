#!/bin/sh
# Create 50 items so the "open one item" requests in Locust find a real row.
# Usage: scripts/seed.sh http://localhost:8080
set -eu
HOST="${1:-http://localhost:8080}"
i=1
while [ "$i" -le 50 ]; do
  curl -sf -X POST "$HOST/items" \
    -H "Content-Type: application/json" \
    -d "{\"name\":\"Item $i\",\"price_cents\":$((i * 100)),\"stock\":10}" \
    >/dev/null
  i=$((i + 1))
done
echo "seeded 50 items at $HOST"
