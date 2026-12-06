"""A closed report's words are deleted six years after it is closed (the charity's retention schedule; the owner,
6 December 2026; docs/DECISIONS.md, 67).

A report's contact address has always been deleted when the report is closed. What the reader wrote, and the
owner's private note of what was done, stayed with no limit. Six years after a report is closed (the period the
charity keeps its complaints log for, and the time most claims can be brought in), the nightly housekeeping now
blanks what was written, the private note, and the page or briefing it was about. What stays is what the public
corrections log is made of: the day, the kind of report and the public note, if one was given.

Only the standard library and the state database's file are used, so the same module serves every Where They Stand
site on the shared server: change it in one, then copy it.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

REPORT_YEARS = 6


def _years_before(now: datetime, years: int) -> str:
    """The day ``years`` years before ``now``, as the database writes a day (29 February counts as the 28th)."""
    day = now.date()
    try:
        return day.replace(year=day.year - years).isoformat()
    except ValueError:
        return day.replace(year=day.year - years, day=28).isoformat()


def forget_old_reports(state_db: Path, now: datetime, years: int = REPORT_YEARS) -> int:
    """Blank what was written in every report closed more than ``years`` years ago, the owner's private note and
    what it was about, and say how many reports that was. Its day, kind and public note are kept. A report that
    is still open is never touched, however old."""
    state_db = Path(state_db)
    if not state_db.is_file():
        return 0
    with closing(sqlite3.connect(state_db, timeout=30)) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'wts_reports'").fetchone():
            return 0
        done = con.execute(
            "UPDATE wts_reports SET message = '', resolution = NULL, page = NULL, briefing_id = NULL, contact = NULL "
            "WHERE closed_at IS NOT NULL AND substr(closed_at, 1, 10) < ? AND (message != '' OR resolution IS NOT NULL "
            "OR page IS NOT NULL OR briefing_id IS NOT NULL OR contact IS NOT NULL)",
            (_years_before(now, years),)).rowcount
        con.commit()
    return done


def said(done: int, years: int = REPORT_YEARS) -> str:
    """One line for the owner."""
    return f"Reports: {done} closed more than {years} years ago had what was written in them deleted."
