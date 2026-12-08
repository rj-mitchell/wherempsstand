"""Statutory instruments, from the UK Parliament's statutory instruments data (the Statutory Instruments API,
``statutoryinstruments-api.parliament.uk``; Open Parliament Licence v3.0). docs/DECISIONS.md, 94.

A statutory instrument is law made by a minister (or another body) under powers an Act gives them, laid before
Parliament under one of a few procedures. Parliament's tracker gives, for each instrument laid since it began, its
procedure, the body that laid it, the Acts it is made under, when it was made, laid and comes into force, and each
step of its passage through Parliament ("business items"), with links to the business papers, committee reports and
Hansard.

Each update reads the whole list (a few pages of a thousand) and then the details of up to ``per_run`` instruments
(two requests each, one request a second): first those never fetched, newest first, then those whose procedure has
not yet concluded, so the backlog is filled in over a few days and then kept up to date. Kept in its own SQLite file
(``data/statutory_instruments.sqlite``). If the API cannot be reached, or answers in a shape this code does not
recognise, the update logs it and carries on; the last good copy stays.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from hansard.sources.demographics import USER_AGENT

log = logging.getLogger(__name__)

API = "https://statutoryinstruments-api.parliament.uk/api/v2"
PAGE = 1000
_ID = re.compile(r"^[A-Za-z0-9]{6,12}$")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, procedure TEXT, prefix TEXT, number INTEGER, year TEXT,
  made TEXT, commons_laid TEXT, lords_laid TEXT, laid TEXT, listed TEXT, concluded INTEGER DEFAULT 0,
  detail TEXT, items TEXT, fetched TEXT
);
CREATE INDEX IF NOT EXISTS instruments_laid ON instruments (laid);
"""


def _day(value: Any) -> str | None:
    s = str(value or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None


class StatutoryStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(_SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=30)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # writing
    def upsert_listed(self, rows: list[dict[str, Any]], open_ids: set[str] | None, now: str) -> int:
        """The list's own fields for each instrument; ``open_ids``: those whose procedure has not concluded (None when
        that list could not be read, which changes nothing)."""
        n = 0
        with self.connect() as con:
            for v in rows:
                iid = str(v.get("id") or "")
                name = str(v.get("name") or "").strip()
                if not _ID.match(iid) or not name:
                    continue
                proc = (v.get("procedure") or {}).get("name") if isinstance(v.get("procedure"), dict) else None
                commons, lords = _day(v.get("commonsLayingDate")), _day(v.get("lordsLayingDate"))
                laid = min(d for d in (commons, lords) if d) if (commons or lords) else None
                number = v.get("paperNumber") if isinstance(v.get("paperNumber"), int) else None
                con.execute("""
                    INSERT INTO instruments (id, name, procedure, prefix, number, year, made, commons_laid, lords_laid,
                                             laid, listed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO UPDATE SET name = excluded.name, procedure = excluded.procedure,
                      prefix = excluded.prefix, number = excluded.number, year = excluded.year, made = excluded.made,
                      commons_laid = excluded.commons_laid, lords_laid = excluded.lords_laid, laid = excluded.laid,
                      listed = excluded.listed""",
                            [iid, name, proc, v.get("paperPrefix"), number, v.get("paperYear"),
                             _day(v.get("paperMadeDate")), commons, lords, laid, now])
                n += 1
            if open_ids is not None:
                con.execute("UPDATE instruments SET concluded = 1")
                con.executemany("UPDATE instruments SET concluded = 0 WHERE id = ?", [[i] for i in open_ids])
        return n

    def save_detail(self, iid: str, detail: dict[str, Any], items: list[dict[str, Any]], now: str) -> None:
        with self.connect() as con:
            con.execute("UPDATE instruments SET detail = ?, items = ?, fetched = ? WHERE id = ?",
                        [json.dumps(detail), json.dumps(items), now, iid])

    def to_fetch(self, limit: int, stale_before: str) -> list[str]:
        """Never fetched first (newest laid first), then those still before Parliament, fetched longest ago."""
        with self.connect() as con:
            new = [r[0] for r in con.execute(
                "SELECT id FROM instruments WHERE fetched IS NULL ORDER BY laid DESC NULLS LAST, id LIMIT ?",
                [limit]).fetchall()]
            if len(new) >= limit:
                return new
            more = [r[0] for r in con.execute(
                "SELECT id FROM instruments WHERE fetched IS NOT NULL AND concluded = 0 AND fetched < ? "
                "ORDER BY fetched LIMIT ?", [stale_before, limit - len(new)]).fetchall()]
        return new + more

    # reading
    def get(self, iid: str) -> dict[str, Any] | None:
        if not _ID.match(iid or ""):
            return None
        with self.connect() as con:
            row = con.execute("SELECT * FROM instruments WHERE id = ?", [iid]).fetchone()
        return _row(row) if row else None

    def names(self, ids: list[str]) -> dict[str, str]:
        ids = [i for i in ids if _ID.match(i or "")]
        if not ids:
            return {}
        with self.connect() as con:
            return {r[0]: r[1] for r in con.execute(
                f"SELECT id, name FROM instruments WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()}

    def listing(self, year: str | None = None) -> list[dict[str, Any]]:
        """Instruments by the year they were first laid (or made, if never laid), newest first, without details."""
        with self.connect() as con:
            rows = con.execute("""
                SELECT id, name, procedure, prefix, number, year, made, laid, fetched FROM instruments
                WHERE (? IS NULL OR substr(coalesce(laid, made), 1, 4) = ?)
                ORDER BY coalesce(laid, made) DESC NULLS LAST, name""", [year, year]).fetchall()
        return [dict(r) for r in rows]

    def years(self) -> list[str]:
        with self.connect() as con:
            return [r[0] for r in con.execute(
                "SELECT DISTINCT substr(coalesce(laid, made), 1, 4) AS y FROM instruments WHERE y IS NOT NULL "
                "ORDER BY y DESC").fetchall()]

    def counts(self) -> dict[str, int]:
        with self.connect() as con:
            total, fetched = con.execute("SELECT count(*), count(fetched) FROM instruments").fetchone()
        return {"instruments": total, "with_details": fetched}


def _row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["detail"] = json.loads(d["detail"]) if d.get("detail") else None
    d["items"] = json.loads(d["items"]) if d.get("items") else None
    return d


def _get(client: httpx.Client, url: str, params: dict[str, Any] | None = None) -> Any:
    r = client.get(url, params=params)
    r.raise_for_status()
    return r.json()


def sync(store: StatutoryStore, *, client: httpx.Client | None = None, per_run: int = 300, pause: float = 1.0,
         now: datetime | None = None, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Read the list, then the details of up to ``per_run`` instruments, one request a second."""
    own = client is None
    client = client or httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    stamp = (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale = ((now or datetime.now(UTC)) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out: dict[str, Any] = {"listed": 0, "fetched": 0, "failed": 0}
    try:
        rows: list[dict[str, Any]] = []
        skip = 0
        while True:
            body = _get(client, f"{API}/StatutoryInstrument", {"Take": PAGE, "Skip": skip})
            items = body.get("items") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise ValueError("the list of statutory instruments was not in the expected shape")
            rows += [i.get("value") or {} for i in items if isinstance(i, dict)]
            skip += PAGE
            sleep(pause)
            if not items or skip >= int(body.get("totalResults") or 0):
                break
        open_ids: set[str] | None = set()
        skip = 0
        try:
            while True:
                body = _get(client, f"{API}/StatutoryInstrument",
                            {"ParliamentaryProcessConcluded": "false", "Take": PAGE, "Skip": skip})
                items = body.get("items") or []
                open_ids |= {str((i.get("value") or {}).get("id")) for i in items}  # type: ignore[operator]
                skip += PAGE
                sleep(pause)
                if not items or skip >= int(body.get("totalResults") or 0):
                    break
        except (httpx.HTTPError, ValueError, AttributeError):
            open_ids = None  # which have concluded is left as it was
        out["listed"] = store.upsert_listed(rows, open_ids, stamp)
        for iid in store.to_fetch(per_run, stale):
            try:
                detail = _get(client, f"{API}/StatutoryInstrument/{iid}")
                sleep(pause)
                items = _get(client, f"{API}/StatutoryInstrument/{iid}/BusinessItems")
                sleep(pause)
                value = detail.get("value") if isinstance(detail, dict) else None
                if not isinstance(value, dict) or not isinstance(items, list):
                    raise ValueError("not in the expected shape")
                store.save_detail(iid, value, items, stamp)
                out["fetched"] += 1
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("statutory instrument %s not fetched: %s", iid, exc)
                out["failed"] += 1
    finally:
        if own:
            client.close()
    return {**out, **store.counts()}
