"""Each sitting MP's entries in the Register of Members' Financial Interests, as the UK Parliament Members API gives
them (``members-api.parliament.uk``, ``/api/Members/{id}/RegisteredInterests``; Open Parliament Licence v3.0), for
the totals of outside earnings (``hansard/earnings.py``; docs/DECISIONS.md, 95).

Read weekly with the Lords' register (``registers.py``): one request per MP, one at a time with a pause between
them, kept as Parliament gives them (entries since deleted left out), so that every total can be checked against
the entries it was worked out from. If an MP's entries cannot be read, their last copy is kept (with the day it was
read); if none can be, the file is left as it was.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

from hansard.sources.demographics import USER_AGENT
from hansard.sources.registers import MEMBERS_API, PAUSE, REFRESH

log = logging.getLogger(__name__)

FILE = "regmem_commons_api.json"


def sitting_mps(con: Any, on: date | None = None) -> list[tuple[str, str, str]]:
    """(person id, UK Parliament ID, name) of every MP sitting on ``on`` (DuckDB, reference attached)."""
    on = on or date.today()
    return con.execute("""
        SELECT DISTINCT p.person_id, p.datadotparl_id, p.latest_name FROM ref_memberships m
        JOIN ref_persons p ON p.person_id = m.person_id
        WHERE m.house = 'commons' AND m.start <= ? AND m."end" >= ? AND p.datadotparl_id IS NOT NULL
        ORDER BY p.person_id""", [on, on]).fetchall()


def _kept(value: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The API's categories, without deleted entries, and with only the fields the totals use."""
    out = []
    for c in value or []:
        interests = []
        for i in c.get("interests") or []:
            if i.get("deletedWhen"):
                continue
            interests.append({"id": i.get("id"), "interest": i.get("interest") or "",
                              "createdWhen": i.get("createdWhen"),
                              "childInterests": [{"id": k.get("id"), "interest": k.get("interest") or "",
                                                  "createdWhen": k.get("createdWhen")}
                                                 for k in i.get("childInterests") or [] if not k.get("deletedWhen")]})
        out.append({"id": c.get("id"), "name": " ".join((c.get("name") or "").split()), "interests": interests})
    return out


def refresh(path: Path, mps: list[tuple[str, str, str]], *, client: httpx.Client | None = None,
            force: bool = False, sleep: Callable[[float], None] = time.sleep,
            now: datetime | None = None) -> dict[str, Any]:
    """Read every sitting MP's entries (weekly unless ``force``), keeping the last copy of any that fail."""
    path = Path(path)
    now = now or datetime.now(UTC)
    old: dict[str, Any] = {}
    if path.exists():
        try:
            old = json.loads(path.read_text())
        except (OSError, ValueError):
            old = {}
    if not force and old.get("fetched") and now - datetime.fromisoformat(old["fetched"]) < REFRESH:
        return {"updated": False, "fetched": old["fetched"]}
    own = client is None
    client = client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    members: dict[str, Any] = {}
    failed = 0
    try:
        for pid, mnis, name in mps:
            try:
                resp = client.get(MEMBERS_API.format(mnis=mnis))
                if resp.status_code == 429:
                    retry = resp.headers.get("Retry-After", "")
                    sleep(min(int(retry) if retry.isdigit() else 60, 300))
                    resp = client.get(MEMBERS_API.format(mnis=mnis))
                resp.raise_for_status()
                value = resp.json().get("value")
                if not isinstance(value, list):
                    raise ValueError("not in the expected shape")
                members[pid] = {"name": name, "mnis": str(mnis), "read_on": now.date().isoformat(),
                                "categories": _kept(value)}
            except (httpx.HTTPError, ValueError, AttributeError) as exc:
                failed += 1
                log.warning("Register entries for %s not read (%s); keeping the last copy", name, exc)
                if pid in (old.get("members") or {}):
                    members[pid] = old["members"][pid]
            sleep(PAUSE)
    finally:
        if own:
            client.close()
    if failed == len(mps):
        raise ValueError("no MP's register entries could be read")  # the last copy stays as it was
    data = {"read_on": now.date().isoformat(), "fetched": now.isoformat(timespec="seconds"),
            "source": "UK Parliament Members API", "members": members}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)
    return {"updated": True, "mps": len(members), "failed": failed}
