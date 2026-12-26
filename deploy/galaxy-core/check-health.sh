#!/bin/sh
# Exit 0 if the site answers {"status":"ok"} within 10 seconds.
URL="${1:-https://galaxy.galaxydigilabs.com/health}"
curl -fsS --max-time 10 "$URL" | grep -q '"status":"ok"' || { echo "DOWN: $URL"; exit 1; }
echo "UP: $URL"
