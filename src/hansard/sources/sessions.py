"""Parliament's sessions, from its calendar (What's On, ``whatson-api.parliament.uk``; Open Parliament Licence).

A session runs from the State Opening of Parliament to its prorogation or dissolution. Members' pages and the list
of the Lords count votes, spoken contributions and written questions by session (docs/DECISIONS.md, 93). The list is
read again at each update (one request) and kept in the data folder; a copy saved with the code
(``data_static/sessions.json``) is used until the first update has fetched it, or if Parliament's service fails.

Days between two sessions (after a general election, before the State Opening; or between a prorogation and the
next State Opening) count in the session that follows them: Hansard prints them in that session's volumes.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

from hansard.config import STATIC_DIR
from hansard.sources.demographics import USER_AGENT

log = logging.getLogger(__name__)

URL = "https://whatson-api.parliament.uk/calendar/sessions/list.json"
SNAPSHOT = STATIC_DIR / "sessions.json"
FIRST = date(1997, 5, 1)  # the record starts at the general election of 1 May 1997
OPEN = date(9999, 12, 31)


@dataclass(frozen=True)
class Session:
    name: str  # as Parliament names it: "2024–26", "1999–2000", "2019"
    start: date  # the State Opening, or the day Parliament first met after an election
    end: date | None  # the last day, or None while it runs
    from_day: date  # the first day counted in it: the day after the session before it ended
    to_day: date  # the last day counted in it (``OPEN`` while it runs)

    def to_dict(self) -> dict[str, Any]:
        return {"session": self.name, "start": self.start.isoformat(),
                "end": self.end.isoformat() if self.end else None}


def session_name(description: str) -> str:
    """Parliament's "1999-00" as "1999–2000", "2019-19" as "2019", and an en dash in the rest ("2024–26")."""
    m = re.fullmatch(r"\s*(\d{4})\s*-\s*(\d{2})\s*", description or "")
    if not m:
        return (description or "").strip()
    first, last = m.group(1), m.group(2)
    if first[2:] == last:
        return first
    if last == "00":
        return f"{first}–2000"
    return f"{first}–{last}"


def parse(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sessions since the 1997 general election from Parliament's list, oldest first, as kept on disk."""
    out = []
    for s in found:
        try:
            start = date.fromisoformat(str(s["StartDate"])[:10])
        except (KeyError, ValueError):
            continue
        end = str(s.get("EndDate") or "")[:10] or None
        if start < FIRST - timedelta(days=31) or (end and end < FIRST.isoformat()):
            continue
        out.append({"session": session_name(str(s.get("CommonsDescription") or "")), "start": start.isoformat(),
                    "end": end})
    return sorted(out, key=lambda s: s["start"])


def refresh(path: Path, *, client: httpx.Client | None = None) -> dict[str, Any]:
    """Read the list again; keep the last good copy if Parliament's service fails or answers with nothing."""
    own = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    try:
        r = client.get(URL)
        r.raise_for_status()
        sessions = parse(r.json())
    finally:
        if own:
            client.close()
    if not sessions:
        raise ValueError("Parliament's calendar gave no sessions")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(sessions, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(path)
    return {"sessions": len(sessions), "latest": sessions[-1]["session"]}


def load(path: Path | None, today: date | None = None) -> list[Session]:
    """The sessions, oldest first, from the copy in the data folder or else the one saved with the code. A session
    whose end is still to come (Parliament's calendar gives the end it expects) runs to ``OPEN``, and so does the
    last one."""
    raw: list[dict[str, Any]] = []
    for f in (path, SNAPSHOT):
        if f is None:
            continue
        try:
            raw = json.loads(f.read_text())
            if raw:
                break
        except (OSError, ValueError):
            continue
    today = today or date.today()
    out: list[Session] = []
    for i, s in enumerate(sorted(raw, key=lambda s: s["start"])):
        start = date.fromisoformat(s["start"])
        end = date.fromisoformat(s["end"]) if s.get("end") else None
        if end is not None and end >= today:
            end = None
        last = i == len(raw) - 1
        from_day = FIRST if not out else out[-1].to_day + timedelta(days=1)
        out.append(Session(s["session"], start, end, from_day, OPEN if end is None or last else end))
        if end is None:
            break  # a session still running is the last one counted
    return out
