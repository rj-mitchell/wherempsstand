"""A division's own page on votes.parliament.uk, Parliament's record of votes.

Parliament's pages are addressed by its own division ids, which the record here does not carry. They are looked up
when a reader first follows the link (from Parliament's Commons Votes and Lords Votes APIs, by the day and the
division's number), kept on disk, and never looked up again. When the lookup fails the reader is sent to the
division in the official report instead, so the link always leads somewhere (docs/DECISIONS.md, 89).
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

import httpx

from hansard.sources.demographics import USER_AGENT

log = logging.getLogger(__name__)

SEARCH = {"commons": "https://commonsvotes-api.parliament.uk/data/divisions.json/search"
                     "?queryParameters.startDate={day}&queryParameters.endDate={day}&queryParameters.take=100",
          "lords": "https://lordsvotes-api.parliament.uk/data/Divisions/search?StartDate={day}&EndDate={day}&take=100"}
PAGE = {"commons": "https://votes.parliament.uk/Votes/Commons/Division/{id}",
        "lords": "https://votes.parliament.uk/Votes/Lords/Division/{id}"}
_lock = threading.Lock()


def _ids(house: str, found: list[dict[str, Any]]) -> dict[int, int]:
    """{division number: Parliament's division id} from one day's search results."""
    out: dict[int, int] = {}
    for d in found:
        number = d.get("Number") if house == "commons" else d.get("number")
        pid = d.get("DivisionId") if house == "commons" else d.get("divisionId")
        if isinstance(number, int) and isinstance(pid, int):
            out[number] = pid
    return out


def page_url(house: str, day: str, number: int, cache: Path, *, client: httpx.Client | None = None) -> str | None:
    """The division's page on votes.parliament.uk, or None when Parliament's APIs do not give it."""
    if house not in SEARCH:
        return None
    key = f"{house}/{day}"
    with _lock:
        try:
            known: dict[str, dict[str, int]] = json.loads(cache.read_text())
        except (OSError, ValueError):
            known = {}
    ids = known.get(key)
    if ids is None:
        own = client is None
        client = client or httpx.Client(timeout=8, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        try:
            r = client.get(SEARCH[house].format(day=day))
            r.raise_for_status()
            found = r.json()
        except (httpx.HTTPError, ValueError):
            log.warning("votes.parliament.uk: no division ids for %s", key)
            return None
        finally:
            if own:
                client.close()
        ids = {str(n): i for n, i in _ids(house, found if isinstance(found, list) else []).items()}
        if ids:  # a day with none found is asked again next time (the APIs may not have it yet)
            with _lock:
                try:
                    known = json.loads(cache.read_text())
                except (OSError, ValueError):
                    known = {}
                known[key] = ids
                cache.parent.mkdir(parents=True, exist_ok=True)
                tmp = cache.with_suffix(".tmp")
                tmp.write_text(json.dumps(known))
                tmp.replace(cache)
    pid = ids.get(str(number))
    return PAGE[house].format(id=pid) if pid else None
