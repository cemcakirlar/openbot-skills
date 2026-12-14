#!/usr/bin/env bash
# Runs inside one OpenBot host container.
#
#   hostctl-run.sh <server name> <claim file>
#
# Expects the one-time claim in the work folder named by the caller's config.
# Signs this host in to the account, prints the state before and after, then
# deletes the claim and this script. It never echoes the claim.
set -uo pipefail

server="${1:-}"
claim_file="${2:-}"

echo "== host $(hostname) =="
echo "== before =="
openbot status 2>&1 || true

if [ -z "$server" ]; then
  echo "error: no server name given"
elif [ -z "$claim_file" ] || [ ! -s "$claim_file" ]; then
  echo "error: no claim file given or missing"
else
  printf '%s' "$(cat "$claim_file")" | openbot login --claim --name "$server"
  echo "login exit=$?"
fi

# docker cp left these root owned, so the container user cannot unlink them;
# the caller blanks them over the API instead.
rm -f "$claim_file" "$0" || true

echo "== after =="
openbot status 2>&1 || true
