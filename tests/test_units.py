"""The server's units that start a container: each names its containers and removes them however the unit ends.

When systemd gives up on a run (TimeoutStartSec) it stops `docker compose run`, not the container that started, which
then runs on unseen: Where Councils Stand's update of 20 November 2026 was still running ten days later, beside every
update since. Named, a container is removed by the unit's last ExecStopPost, and one left over stops the next run
starting beside it (the name is taken, so the unit fails and its failure alert says so)."""

from __future__ import annotations

import re
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"


def directives(text: str) -> list[tuple[str, str]]:
    """Each directive of a unit, with its continuation lines joined."""
    out, joined = [], ""
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        joined += line.rstrip("\\").strip() + " " if line.endswith("\\") else line.strip()
        if not line.endswith("\\"):
            if "=" in joined:
                key, _, value = joined.partition("=")
                out.append((key.strip(), value.strip()))
            joined = ""
    return out


def test_every_unit_that_starts_a_container_names_it_and_removes_it_however_the_unit_ends():
    units = [p for p in sorted(DEPLOY.glob("*.service")) if "docker compose run" in p.read_text()]
    assert units
    seen: set[str] = set()
    for unit in units:
        found = directives(unit.read_text())
        runs = [v for _, v in found if "docker compose run" in v]
        names = [re.search(r"docker compose run --name (\S+) ", v).group(1) for v in runs]
        assert all(n.startswith(unit.stem) for n in names), unit.name
        assert len(set(names)) == len(names) and not seen & set(names), unit.name
        seen |= set(names)
        stop_posts = [v for k, v in found if k == "ExecStopPost"]
        assert stop_posts and stop_posts[-1] == "-/usr/bin/docker rm -f " + " ".join(names), unit.name
