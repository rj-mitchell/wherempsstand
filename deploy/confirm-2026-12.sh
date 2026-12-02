#!/usr/bin/env bash
# The confirming run after the audit of December 2026, once: the questions only the live model can settle, most
# useful first (eval/confirm-2026-12.toml; docs/EVALUATION.md, "The audit run of December 2026"). Run it after the
# audit's fixes are deployed, with the most it may spend, in dollars (about $0.074 a question: 20 questions, $1.48;
# a lower limit stops it after the first questions, which are the most useful):
#
#   systemd-run --unit=confirm-run --property=TimeoutStartSec=infinity bash /opt/hansardgpt/deploy/confirm-2026-12.sh 1.5
#   journalctl -u confirm-run -f
#
# The questions are read from the main branch without touching the checkout, as deploy/audit-2026-12.sh reads them.
# The run and the briefings it kept are packed into /root/confirm-2026-12/mps-confirm.tgz for the owner to send.
set -u
MAX_COST=${1:?give the most the run may spend, in dollars}
OUT=/root/confirm-2026-12
mkdir -p "$OUT"

cd /opt/hansardgpt/deploy || exit 1
git -C /opt/hansardgpt fetch -q origin main &&
  git -C /opt/hansardgpt show origin/main:eval/confirm-2026-12.toml > "$OUT/mps-questions.toml" || {
  echo "✗ Where MPs Stand's confirming questions could not be read"; exit 1; }
docker compose run --rm -T --name confirm-mps -v "$OUT/mps-questions.toml:/app/eval/confirm.toml:ro" \
  -e HANSARD_EVAL_QUESTIONS=/app/eval/confirm.toml app hansard eval run --max-cost "$MAX_COST" \
  --record-fixtures /data/eval/confirm-fixtures
docker compose run --rm -T --no-deps app sh -c \
  'cd /data/eval && tar -cz confirm-fixtures $(ls -t runs/*.json | head -1)' > "$OUT/mps-confirm.tgz"
echo "==> Done. To send:"
ls -l "$OUT"/*.tgz
