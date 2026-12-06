#!/usr/bin/env bash
# The browser test for measurement, on this site with its switch on in a test build (the charity's
# family/MEASUREMENT.md, "Tests"; docs/DECISIONS.md, 71). CI's "measurement" job runs it; so can a maintainer:
#
#   (cd web && npm ci && npm run build) && bash scripts/measure-ci.sh
#
# It finishes the draft of the measurement privacy notice in the build only (the site refuses to start with the
# switch on while the notice still says NNNNNNN or "(draft"), starts the site on a made-up tag with no data, and
# runs scripts/measure-check.mjs against a static page and the app's home page: nothing goes to Google before
# "Accept", the two buttons look the same, "Reject" stores only the choice, and withdrawing deletes Google's
# cookies. The test answers every request to Google itself, so nothing leaves this computer. Needs Node 22 and
# Playwright with Chromium. Nothing in the repository is changed: web/dist is the build's own folder.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${MEASURE_PORT:-8017}"
notice=web/dist/privacy-measurement.html
[[ -f "$notice" ]] || { echo "no $notice: build the pages first (cd web && npm ci && npm run build)" >&2; exit 2; }
cp "$notice" "$notice.as-built"
data="$(mktemp -d)"
cleanup() {
  [[ -n "${server:-}" ]] && kill "$server" 2>/dev/null || true
  mv -f "$notice.as-built" "$notice"
  rm -rf "$data"
}
trap cleanup EXIT
sed -i -e 's/NNNNNNN/1234567/g' -e 's/ (draft, for when measurement is turned on)//' "$notice"

HANSARD_DATA_DIR="$data" HANSARD_ADS_MEASUREMENT=1 HANSARD_ADS_TAG=AW-123456789 \
  uv run hansard serve --host 127.0.0.1 --port "$PORT" >"$data/serve.log" 2>&1 &
server=$!
for _ in $(seq 1 60); do
  curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
  kill -0 "$server" 2>/dev/null || { cat "$data/serve.log" >&2; exit 1; }
  sleep 1
done
curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null || { cat "$data/serve.log" >&2; exit 1; }

failed=0
for page in /privacy /; do
  node scripts/measure-check.mjs "http://127.0.0.1:$PORT$page" || failed=1
  echo
done
exit "$failed"
