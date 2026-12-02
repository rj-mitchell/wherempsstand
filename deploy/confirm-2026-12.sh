#!/usr/bin/env bash
# The confirming runs after the audit of December 2026, once, for all three briefing sites (docs/EVALUATION.md, "The
# audit run of December 2026", in each site's repository). Run it after the audit's fixes are deployed on all three
# (deploy/update.sh), so that it outlives the connection, and read its progress with journalctl:
#
#   systemd-run --unit=confirm-run --property=TimeoutStartSec=infinity bash /opt/hansardgpt/deploy/confirm-2026-12.sh
#   journalctl -u confirm-run -f
#
# In order, cheapest and most informative first:
#   1. how each audit question is read now, and the evidence found, with no briefing written (a few cents in all);
#   2. each site's confirming questions (eval/confirm-2026-12.toml; Councils: eval/audit-2026-12-confirm.toml), the
#      ones only a live run can settle, most useful first;
#   3. Where MPs Stand's whole test set again, to compare with the run of 2 December now that quotations must be exact.
# Each run stops at its own limit (in dollars, below; together about $13.40). Questions are read from each repository's
# main branch without touching the checkout. The results are packed into /root/confirm-2026-12/ for the owner to send.
set -u
OUT=/root/confirm-2026-12
mkdir -p "$OUT"
MPS_CONFIRM=1.6 COUNTRIES_CONFIRM=3.6 COUNCILS_CONFIRM=2.4 MPS_TESTSET=5.8

questions() {  # <repository folder> <file on main> <file to write>
  git -C "$1" fetch -q origin main && git -C "$1" show "origin/main:$2" > "$3"
}

echo "==> 1. How each audit question is read now (no briefings)"
cd /opt/hansardgpt/deploy || exit 1
if questions /opt/hansardgpt eval/audit-2026-12.toml "$OUT/mps-audit-questions.toml"; then
  docker compose run --rm -T --name confirm-mps-plans -v "$OUT/mps-audit-questions.toml:/app/eval/audit.toml:ro" \
    app hansard eval plans --questions /app/eval/audit.toml --out /data/eval/confirm-plans 2>&1 | tee "$OUT/mps-plans.log"
fi
cd /opt/wherecouncilsstand/deploy || exit 1
if questions /opt/wherecouncilsstand eval/audit-2026-12.toml "$OUT/councils-audit-questions.toml"; then
  docker compose run --rm -T --name confirm-councils-read \
    -v "$OUT/councils-audit-questions.toml:/app/eval/questions.toml:ro" \
    app councils evaluate --with-model 2>&1 | tee "$OUT/councils-read.log"
fi
cd /opt/wherecountriesstand/deploy || exit 1
docker compose run --rm -T --name confirm-countries-read app wcs evaluate --no-save \
  --only ussr-usa-1962 --only symbol-s-res-2728 --only symbol-draft-s-2024-312 2>&1 | tee "$OUT/countries-read.log"

echo "==> 2. Where MPs Stand: the confirming questions"
cd /opt/hansardgpt/deploy || exit 1
if questions /opt/hansardgpt eval/confirm-2026-12.toml "$OUT/mps-questions.toml"; then
  docker compose run --rm -T --name confirm-mps -v "$OUT/mps-questions.toml:/app/eval/confirm.toml:ro" \
    -e HANSARD_EVAL_QUESTIONS=/app/eval/confirm.toml app hansard eval run --max-cost "$MPS_CONFIRM" \
    --record-fixtures /data/eval/confirm-fixtures
else
  echo "✗ Where MPs Stand's confirming questions could not be read"
fi

echo "==> 2. Where Countries Stand: the confirming questions"
cd /opt/wherecountriesstand/deploy || exit 1
if questions /opt/wherecountriesstand eval/confirm-2026-12.toml "$OUT/countries-questions.toml"; then
  docker compose run --rm -T --name confirm-countries -v "$OUT/countries-questions.toml:/app/eval/questions.toml:ro" \
    app wcs eval run --max-cost "$COUNTRIES_CONFIRM" --record-fixtures /data/eval/confirm-fixtures
  docker compose run --rm -T --no-deps app sh -c \
    'cd /data/eval && tar -cz confirm-fixtures $(ls -t runs/*.json | head -1)' > "$OUT/countries-confirm.tgz"
else
  echo "✗ Where Countries Stand's confirming questions could not be read"
fi

echo "==> 2. Where Councils Stand: the confirming questions"
cd /opt/wherecouncilsstand/deploy || exit 1
if questions /opt/wherecouncilsstand eval/audit-2026-12-confirm.toml "$OUT/councils-questions.toml"; then
  docker compose run --rm -T --name confirm-councils -v "$OUT/councils-questions.toml:/app/eval/questions.toml:ro" \
    app councils eval run --max-cost "$COUNCILS_CONFIRM" --record-fixtures /data/eval/confirm-fixtures
  docker compose run --rm -T --no-deps app sh -c \
    'cd /data/eval && tar -cz confirm-fixtures $(ls -t runs/*.json | head -1)' > "$OUT/councils-confirm.tgz"
else
  echo "✗ Where Councils Stand's confirming questions could not be read"
fi

echo "==> 3. Where MPs Stand: the whole test set again"
cd /opt/hansardgpt/deploy || exit 1
docker compose run --rm -T --name confirm-mps-testset app hansard eval run --max-cost "$MPS_TESTSET"
docker compose run --rm -T --no-deps app sh -c \
  'cd /data/eval && tar -cz confirm-fixtures confirm-plans $(ls -t runs/*.json | head -2)' > "$OUT/mps-confirm.tgz"

cd "$OUT" && tar -cf confirm-2026-12.tar ./*.tgz ./*.log
echo "==> Done. To send: $OUT/confirm-2026-12.tar"
ls -l "$OUT"
