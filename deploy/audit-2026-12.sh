#!/usr/bin/env bash
# The owner's audit run of 1 December 2026, once: realistic questions the test sets cover least, put to each briefing
# site's real pipeline with every briefing kept, for review (docs/EVALUATION.md, "The audit run of December 2026").
# Run it so that it outlives the connection, and read its progress with journalctl:
#
#   systemd-run --unit=audit-run --property=TimeoutStartSec=infinity bash /opt/hansardgpt/deploy/audit-2026-12.sh
#   journalctl -u audit-run -f
#
# Each site's questions are read from its repository's main branch (eval/audit-2026-12.toml) without touching the
# checkout, and given to `eval run` in place of the test set for that run only. Each run stops at its own limit. The
# results, each site's run and the briefings it kept, are packed into /root/audit-2026-12/ for the owner to send.
set -u
OUT=/root/audit-2026-12
mkdir -p "$OUT"

questions() {  # <repository folder> <file to write>
  git -C "$1" fetch -q origin main && git -C "$1" show origin/main:eval/audit-2026-12.toml > "$2"
}

echo "==> Where MPs Stand: the test set again (the per-speaker fix), then the audit questions"
cd /opt/hansardgpt/deploy || exit 1
docker compose run --rm -T --name audit-mps-testset app hansard eval run --max-cost 7
if questions /opt/hansardgpt "$OUT/mps-questions.toml"; then
  docker compose run --rm -T --name audit-mps -v "$OUT/mps-questions.toml:/app/eval/audit.toml:ro" \
    -e HANSARD_EVAL_QUESTIONS=/app/eval/audit.toml app hansard eval run --max-cost 16 --record-fixtures /data/eval/audit-fixtures
  docker compose run --rm -T --no-deps app sh -c \
    'cd /data/eval && tar -cz audit-fixtures $(ls -t runs/*.json | head -2)' > "$OUT/mps-audit.tgz"
else
  echo "✗ Where MPs Stand's audit questions could not be read"
fi

echo "==> Where Countries Stand: the audit questions"
cd /opt/wherecountriesstand/deploy || exit 1
if questions /opt/wherecountriesstand "$OUT/countries-questions.toml"; then
  docker compose run --rm -T --name audit-countries -v "$OUT/countries-questions.toml:/app/eval/questions.toml:ro" \
    app wcs eval run --max-cost 15 --record-fixtures /data/eval/audit-fixtures
  docker compose run --rm -T --no-deps app sh -c \
    'cd /data/eval && tar -cz audit-fixtures $(ls -t runs/*.json | head -1)' > "$OUT/countries-audit.tgz"
else
  echo "✗ Where Countries Stand's audit questions could not be read"
fi

echo "==> Where Councils Stand: the audit questions"
cd /opt/wherecouncilsstand/deploy || exit 1
if questions /opt/wherecouncilsstand "$OUT/councils-questions.toml"; then
  docker compose run --rm -T --name audit-councils -v "$OUT/councils-questions.toml:/app/eval/questions.toml:ro" \
    app councils eval run --max-cost 9 --record-fixtures /data/eval/audit-fixtures
  docker compose run --rm -T --no-deps app sh -c \
    'cd /data/eval && tar -cz audit-fixtures $(ls -t runs/*.json | head -1)' > "$OUT/councils-audit.tgz"
else
  echo "✗ Where Councils Stand's audit questions could not be read"
fi

echo "==> Done. To send:"
ls -l "$OUT"/*.tgz
