"""What the site has erased, kept so that a restore from a backup cannot bring it back (the charity's privacy plan
of December 2026, Part C, item 8; docs/DECISIONS.md, 71).

A backup is the state database as it was that night, and backups are kept for about two months. Something erased
since then is still in the backup: the contact address of a report closed last week, the confirming address of a
statement, a statement its author withdrew, a briefing withdrawn because its question named someone. Restore that
backup and all of it would be back, and some of it shown again.

So the site keeps a record of erasures, ``erased.jsonl``, beside the state database and outside it (a restore
replaces the database and leaves the record). Each line says what was erased by its number and its time of
arrival, and never by a name, an address or a word of what was sent:

    {"what": "report-contact", "id": 41, "at": "2026-12-01T09:30:00+00:00"}
    {"what": "statement", "id": 7, "at": "…", "status": "withdrawn", "closed_at": "…", "email": false}
    {"what": "briefing", "id": "q3k4u3vqh8", "at": "…", "withdrawn_at": "…", "reason": "It named a private person."}

``note`` adds what the database has erased and the record does not yet say: each night (the nightly tidy), and
before every backup or restore, so a restore first records what the database it is about to replace had erased.
``reapply`` does to the database whatever the record says and the database does not: when the site starts, each
night, and by hand (`reapply-erased`). It is safe to run at any time: where nothing was restored it changes nothing.

A number alone would not do, since a database restored to an earlier night gives its next report the number of
one that came after the backup; so a row is only ever matched by its number and its time of arrival together.

Only the standard library and the state database's file are used, so the same module serves every Where They Stand
site on the shared server: change it in one, then copy it. A site adds what is its own with ``extra`` (a table of
its own, a list kept outside the database).
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable, Iterable
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

RECORD = "erased.jsonl"
# Backups are kept for 60 nights off site. An erasure is remembered a little longer than any backup that could
# hold what was erased.
KEEP_DAYS = 70
# A report nobody decided loses its contact address after three months, and a statement's confirming address goes
# three months after the statement ends: both by the nightly tidy, which does it again after a restore. What the
# record must remember is what a time alone cannot put back.
THREE_MONTHS = 93
ENDED = ("declined", "withdrawn", "removed")

Entry = dict[str, Any]
# A site's own kind of erasure: (what it is called, how to find the ones the database holds, how to put one back).
# ``find`` gives the entries (each with "what", "id" and "at"); ``put_back`` is given one entry and says whether it
# changed the database.
Extra = tuple[str, Callable[[sqlite3.Connection, str], Iterable[Entry]], Callable[[sqlite3.Connection, Entry], bool]]


def record_path(state_db: Path) -> Path:
    return Path(state_db).with_name(RECORD)


def _tables(con: sqlite3.Connection) -> set[str]:
    return {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _connect(state_db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(state_db, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def _day(now: datetime, days_ago: int) -> str:
    return (now - timedelta(days=days_ago)).date().isoformat()


def _key(entry: Entry) -> tuple[str, str, str]:
    return str(entry.get("what")), str(entry.get("id")), str(entry.get("at"))


def read(state_db: Path) -> list[Entry]:
    """The record's entries, oldest first. A line that cannot be read is left out, never guessed at."""
    path = record_path(state_db)
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and {"what", "id", "at"} <= set(entry):
            out.append(entry)
    return out


def _write(state_db: Path, entries: list[Entry]) -> None:
    path = record_path(state_db)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in entries), encoding="utf-8")
    os.chmod(fresh, 0o600)  # numbers and times only, but the owner's alone all the same
    os.replace(fresh, path)


def _erased_now(con: sqlite3.Connection, now: datetime, extra: Iterable[Extra]) -> list[Entry]:
    """What the database holds as erased, of the age a backup could still hold as it was before."""
    tables, found = _tables(con), []
    since = _day(now, KEEP_DAYS)
    if "wts_reports" in tables:
        # a report with no contact, closed in the last weeks or sent within the last three months and a bit: an
        # older one had lost its address before the oldest backup was made
        rows = con.execute(
            "SELECT id, at FROM wts_reports WHERE contact IS NULL AND (substr(at, 1, 10) >= ? OR "
            "substr(coalesce(closed_at, ''), 1, 10) >= ?)", (_day(now, KEEP_DAYS + THREE_MONTHS), since))
        found += [{"what": "report-contact", "id": r["id"], "at": r["at"]} for r in rows]
    if "wts_statements" in tables:
        marks = ", ".join("?" for _ in ENDED)
        rows = con.execute(
            f"SELECT id, at, status, closed_at, email IS NOT NULL AS has_email FROM wts_statements WHERE status IN "
            f"({marks}) AND substr(coalesce(closed_at, ''), 1, 10) >= ?", (*ENDED, _day(now, KEEP_DAYS + THREE_MONTHS)))
        found += [{"what": "statement", "id": r["id"], "at": r["at"], "status": r["status"],
                   "closed_at": r["closed_at"], "email": bool(r["has_email"])} for r in rows]
    if "wts_briefings" in tables:
        rows = con.execute(
            "SELECT id, created_at, withdrawn_at, withdrawn_reason FROM wts_briefings WHERE withdrawn_at IS NOT NULL "
            "AND substr(withdrawn_at, 1, 10) >= ?", (since,))
        found += [{"what": "briefing", "id": r["id"], "at": r["created_at"], "withdrawn_at": r["withdrawn_at"],
                   "reason": r["withdrawn_reason"]} for r in rows]
    for _what, find, _put_back in extra:
        found += list(find(con, since))
    return found


def _too_old(entry: Entry, now: datetime) -> bool:
    """Whether no backup still kept could hold what this entry says was erased."""
    when = str(entry.get("closed_at") or entry.get("withdrawn_at") or entry.get("noted") or entry.get("at") or "")[:10]
    limit = KEEP_DAYS + (THREE_MONTHS if entry.get("what") in ("report-contact", "statement") else 0)
    return bool(when) and when < _day(now, limit)


def note(state_db: Path, now: datetime, extra: Iterable[Extra] = ()) -> int:
    """Add to the record what the database has erased and the record does not say, drop what is too old to be in
    any backup, and say how many entries were added. Nothing is ever taken from the record because the database
    no longer agrees with it: after a restore that is exactly the case the record is for."""
    state_db = Path(state_db)
    if not state_db.is_file():
        return 0
    with closing(_connect(state_db)) as con:
        now_erased = _erased_now(con, now, tuple(extra))
    kept = {_key(e): e for e in read(state_db)}
    added = changed = 0
    for entry in now_erased:
        key = _key(entry)
        if key not in kept:
            added += 1
            kept[key] = {**entry, "noted": now.isoformat()}
        elif entry.get("what") == "statement" and kept[key].get("email") and not entry.get("email"):
            changed += 1
            kept[key] = {**kept[key], "email": False}  # its address has gone since it was first noted
    entries = [e for e in kept.values() if not _too_old(e, now)]
    if added or changed or len(entries) != len(kept):
        _write(state_db, entries)
    return added


def reapply(state_db: Path, now: datetime, extra: Iterable[Extra] = (),
            forget_cached: Callable[[str], Any] | None = None) -> dict[str, int]:
    """Do to the database whatever the record says was erased and the database still holds, and count each kind:
    a report's contact address deleted again, a statement ended again (and its address deleted, if it had gone),
    a briefing withdrawn again with the reason and the date it had. ``forget_cached`` is the site's way of dropping
    a withdrawn briefing's cached answers. Where nothing was restored, nothing is changed."""
    state_db = Path(state_db)
    done = {"report-contact": 0, "statement": 0, "briefing": 0}
    extras = {what: put_back for what, _find, put_back in extra}
    done.update(dict.fromkeys(extras, 0))
    entries = read(state_db)
    if not entries or not state_db.is_file():
        return done
    withdrawn_again: list[str] = []
    with closing(_connect(state_db)) as con:
        tables = _tables(con)
        for e in entries:
            what = e["what"]
            if what == "report-contact" and "wts_reports" in tables:
                changed = con.execute("UPDATE wts_reports SET contact = NULL WHERE id = ? AND at = ? AND contact "
                                      "IS NOT NULL", (e["id"], e["at"])).rowcount
            elif what == "statement" and "wts_statements" in tables:
                changed = con.execute(
                    "UPDATE wts_statements SET status = ?, closed_at = ? WHERE id = ? AND at = ? AND status NOT IN "
                    f"({', '.join('?' for _ in ENDED)})", (e["status"], e["closed_at"], e["id"], e["at"], *ENDED)).rowcount
                if changed and "wts_statement_log" in tables:
                    con.execute("INSERT INTO wts_statement_log (statement, at, action, note) VALUES (?, ?, ?, ?)",
                                (e["id"], now.isoformat(), e["status"],
                                 "Ended again after a restore from a backup made before it ended."))
                if not e.get("email"):
                    changed += con.execute("UPDATE wts_statements SET email = NULL WHERE id = ? AND at = ? AND email "
                                           "IS NOT NULL", (e["id"], e["at"])).rowcount
                changed = int(bool(changed))
            elif what == "briefing" and "wts_briefings" in tables:
                changed = con.execute(
                    "UPDATE wts_briefings SET withdrawn_at = ?, withdrawn_reason = ? WHERE id = ? AND created_at = ? "
                    "AND withdrawn_at IS NULL", (e["withdrawn_at"], e.get("reason"), e["id"], e["at"])).rowcount
                if changed:
                    withdrawn_again.append(str(e["id"]))
            elif what in extras:
                changed = int(bool(extras[what](con, e)))
            else:
                continue
            done[what] = done.get(what, 0) + changed
        con.commit()
    for briefing_id in withdrawn_again:  # or the same question would be answered with it from the cache
        if forget_cached is not None:
            forget_cached(briefing_id)
    return done


def said(done: dict[str, int], added: int | None = None) -> str:
    """One line for the owner: what was put back as erased, and how many erasures were newly noted."""
    words = {"report-contact": "report contact address(es) deleted", "statement": "statement(s) ended",
             "briefing": "briefing(s) withdrawn"}
    parts = [f"{n} {words.get(what, what)}" for what, n in done.items() if n]
    line = ("Erased again after a restore: " + ", ".join(parts) + "." if parts
            else "Nothing erased had come back: no restore to make good.")
    return line if added is None else f"{line} {added} new erasure(s) noted in {RECORD}."
