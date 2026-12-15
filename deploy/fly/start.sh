#!/bin/bash
# Runs Oxigraph and nginx side by side. If either stops, the container exits,
# so Fly restarts the machine instead of serving the page with no data behind it.
STORE="${STORE:-/store}"
OXIGRAPH="${OXIGRAPH:-/usr/local/bin/oxigraph}"

# --timeout-s: stops runaway queries
# --union-default-graph: a query without GRAPH sees every graph, all 12 snapshots at once;
#   the explorer narrows that with default-graph-uri parameters
# --cors: lets other people's web pages query the endpoint
"$OXIGRAPH" serve-read-only --location "$STORE" --bind 127.0.0.1:7878 \
  --timeout-s 30 --union-default-graph --cors &
nginx -g "daemon off;" &

wait -n
status=$?
echo "a server process exited with status $status; stopping" >&2
kill $(jobs -p) 2>/dev/null
exit "$status"
