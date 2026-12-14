#!/bin/bash
# Runs INSIDE one OpenBot host container.
#
#   bash /tmp/hostctl-run.sh <server name>
#
# Expects the one-time claim at /tmp/hostctl-claim.txt. Signs this host in to
# the account, prints the state before and after, then deletes the claim and
# this script. It never echoes the claim.
set -uo pipefail

server="${1:-}"
claim_file=/tmp/hostctl-claim.txt

echo "== host $(hostname) =="
echo "== before =="
openbot status 2>&1 || true

if [ -z "$server" ]; then
  echo "error: no server name given"
elif [ ! -s "$claim_file" ]; then
  echo "error: no claim at $claim_file"
else
  printf '%s' "$(cat "$claim_file")" | openbot login --claim --name "$server"
  echo "login exit=$?"
fi

# docker cp left these root owned, so a non-root user cannot unlink them
# in a sticky /tmp; the caller blanks them over the API instead.
rm -f "$claim_file" "$0" 2>/dev/null || true

echo "== after =="
openbot status 2>&1 || true
