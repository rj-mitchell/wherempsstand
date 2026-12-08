"""A member's activity in numbers, session by session: votes, spoken contributions and written questions
(docs/DECISIONS.md, 93; the research plan of 8 December 2026, M6).

Plain counts from the record, nothing more: no label ("silent", "inactive", "busy") and no ranking but the reader's
own sort. Each count says what it covers:

* votes: divisions in which they voted aye or no (content or not content in the Lords), including as a teller;
* spoken contributions: each time Hansard records them speaking in the Commons or the Lords, in Westminster Hall or
  in a Public Bill Committee, however short (questions and interventions included), counted once each;
* written questions: the written questions they asked that have been answered, counted in the session in which the
  answer was published (an unanswered question is not in the record).

Each kind starts where the record does, for each House (``coverage``): a session before that has no count for it,
and a session it starts part-way through says from when. The counts are worked out once for everyone whenever the
record changes (a few seconds), then read from memory.
"""

from __future__ import annotations

import threading
from datetime import date
from pathlib import Path
from typing import Any

from hansard.sources.sessions import OPEN, Session
from hansard.sources.sessions import load as load_sessions

SPOKEN = {"commons": ("debates", "westminhall", "standing"), "lords": ("lordspages",)}
WRITTEN = {"commons": ("wrans",), "lords": ("lordswrans",)}
KINDS = ("votes", "spoken", "written_questions")

DEFINITIONS = {
    "votes": "Votes: divisions in which they voted aye or no (content or not content in the Lords), including as a "
             "teller.",
    "spoken": "Spoken contributions: each time Hansard records them speaking in the Commons or the Lords chamber, in "
              "Westminster Hall or in a Public Bill Committee, counted once each however short, questions and "
              "interventions included.",
    "written_questions": "Written questions: the written questions they asked that have been answered, counted in "
                         "the session the answer was published in. A question not yet answered is not in the record.",
    "sessions": "A session runs from the State Opening of Parliament to its prorogation or dissolution, as "
                "Parliament’s calendar gives them; the days between two sessions count in the one that follows.",
    "limits": "These are counts from the record and nothing more. They leave out work outside the chamber, such as "
              "committees, and the record does not say why a member did not vote or speak.",
}


class Activity:
    """Counts by member and session, over a DuckDB connection with the record (``records``, ``votes``,
    ``divisions``) and the reference tables attached."""

    def __init__(self, con: Any, stores: set[str], sessions_file: Path | None, today: date | None = None,
                 lock: threading.Lock | None = None):
        self.con = con
        self.stores = stores
        self._file = sessions_file
        self._today = today
        self._lock = lock or threading.Lock()
        self._version: Any = None
        self._sessions_seen: Any = None
        self._sessions: list[Session] = []
        self.coverage: dict[str, dict[str, date]] = {}

    @property
    def sessions(self) -> list[Session]:
        """Parliament's sessions, read again when the update has fetched a new copy of the list."""
        try:
            seen: Any = self._file.stat().st_mtime_ns if self._file else None
        except OSError:
            seen = None
        if seen != self._sessions_seen or not self._sessions:
            self._sessions = load_sessions(self._file, self._today)
            self._sessions_seen = seen
        return self._sessions

    # building the counts
    def _current_version(self) -> Any:
        parts: list[Any] = [tuple((s.name, s.from_day, s.to_day) for s in self.sessions)]
        if "records" in self.stores:
            parts.append(self.con.execute("SELECT count(*), max(date) FROM records").fetchone())
        if {"votes", "divisions"} <= self.stores:
            parts.append(self.con.execute("SELECT count(*), max(date) FROM votes").fetchone())
        return tuple(parts)

    def ensure(self) -> None:
        with self._lock:
            version = self._current_version()
            if version == self._version:
                return
            con = self.con
            con.execute("CREATE OR REPLACE TABLE activity_sessions (name VARCHAR, ord INTEGER, from_day DATE, "
                        "to_day DATE)")
            con.executemany("INSERT INTO activity_sessions VALUES (?, ?, ?, ?)",
                            [[s.name, i, s.from_day, s.to_day] for i, s in enumerate(self.sessions)])
            parts = []
            coverage: dict[str, dict[str, date]] = {k: {} for k in KINDS}
            if "records" in self.stores:
                spoken = [x for v in SPOKEN.values() for x in v]
                written = [x for v in WRITTEN.values() for x in v]
                # each speech is counted where it was made (a day's file replaces the day's records whole); a
                # written question republished in a later day's file keeps its id, so it is counted once, on its
                # first day
                con.execute("""
                    CREATE OR REPLACE TABLE activity_records AS
                    SELECT xml_person_id, date, source, 'spoken' AS kind, count(*) AS n FROM records
                    WHERE xml_person_id IS NOT NULL AND list_contains(?, source) AND record_type = 'speech'
                    GROUP BY ALL
                    UNION ALL
                    SELECT xml_person_id, date, source, 'written_questions' AS kind, count(*) AS n FROM (
                      SELECT record_id, min(date) AS date, any_value(xml_person_id) AS xml_person_id,
                             any_value(source) AS source
                      FROM records
                      WHERE xml_person_id IS NOT NULL AND list_contains(?, source) AND record_type = 'question'
                      GROUP BY record_id)
                    GROUP BY ALL""", [spoken, written])
                for source, first in con.execute(
                        "SELECT source, min(date) FROM activity_records GROUP BY source").fetchall():
                    for kind, by_house in (("spoken", SPOKEN), ("written_questions", WRITTEN)):
                        for house, sources in by_house.items():
                            if source in sources and (house not in coverage[kind] or first < coverage[kind][house]):
                                coverage[kind][house] = first
                parts.append("""
                    SELECT coalesce(i.person_id, r.xml_person_id) AS person_id, s.name AS session, r.kind,
                           sum(r.n) AS n
                    FROM activity_records r LEFT JOIN ref_person_ids i ON i.xml_id = r.xml_person_id
                    JOIN activity_sessions s ON r.date BETWEEN s.from_day AND s.to_day
                    GROUP BY ALL""")
            if {"votes", "divisions"} <= self.stores:
                for house, first in con.execute("SELECT house, min(date) FROM divisions GROUP BY house").fetchall():
                    coverage["votes"][house] = first
                parts.append("""
                    SELECT coalesce(i.person_id, v.xml_person_id) AS person_id, s.name AS session, 'votes' AS kind,
                           count(DISTINCT v.division_id) AS n
                    FROM votes v LEFT JOIN ref_person_ids i ON i.xml_id = v.xml_person_id
                    JOIN activity_sessions s ON v.date BETWEEN s.from_day AND s.to_day
                    WHERE v.vote IN ('aye', 'no')
                    GROUP BY ALL""")
            if parts:
                con.execute("CREATE OR REPLACE TABLE activity_counts AS " + " UNION ALL ".join(parts))
            else:
                con.execute("CREATE OR REPLACE TABLE activity_counts (person_id VARCHAR, session VARCHAR, "
                            "kind VARCHAR, n BIGINT)")
            self.coverage = coverage
            self._version = version

    def ready(self) -> bool:
        """Whether the counts have been worked out at least once (so reading them holds nothing up)."""
        return self._version is not None

    # what a row may count
    def _row(self, s: Session, houses: set[str], counts: dict[str, int]) -> dict[str, Any]:
        row: dict[str, Any] = {**s.to_dict(), "houses": sorted(houses)}
        partial: dict[str, str] = {}
        for kind in KINDS:
            known = [d for h in houses if (d := self.coverage[kind].get(h)) is not None]
            if not known or min(known) > s.to_day:
                row[kind] = None  # not in the record for this session
                continue
            row[kind] = int(counts.get(kind, 0))
            if min(known) > s.start:  # the record starts part-way through the session
                partial[kind] = min(known).isoformat()
        if partial:
            row["from"] = partial
        return row

    def _windows(self, person_id: str) -> list[tuple[str, date, date]]:
        return [(h, s, e) for h, s, e in self.con.execute(
            'SELECT house, start, "end" FROM ref_memberships WHERE person_id = ? AND house IN (\'commons\', \'lords\')',
            [person_id]).fetchall()]

    def for_person(self, person_id: str) -> dict[str, Any]:
        """Each session they sat in, newest first, with each count (or None where the record has none for it)."""
        self.ensure()
        windows = self._windows(person_id)
        counts: dict[str, dict[str, int]] = {}
        for session, kind, n in self.con.execute(
                "SELECT session, kind, sum(n) FROM activity_counts WHERE person_id = ? GROUP BY ALL",
                [person_id]).fetchall():
            counts.setdefault(session, {})[kind] = int(n)
        rows = []
        for s in self.sessions:
            sat = [(h, a, b) for h, a, b in windows if a <= s.to_day and b >= s.from_day]
            if not sat:
                continue
            row = self._row(s, {h for h, _, _ in sat}, counts.get(s.name, {}))
            first, last = min(a for _, a, _ in sat), max(b for _, _, b in sat)
            if first > s.start:  # elected, or made a peer, during the session
                row["sat_from"] = first.isoformat()
            if last < s.to_day and last != OPEN and (s.end is None or last < s.end):
                row["sat_until"] = last.isoformat()
            rows.append(row)
        rows.reverse()
        return {"sessions": rows, "definitions": DEFINITIONS, "coverage": self._coverage_text()}

    def session(self, name: str | None) -> Session | None:
        if not self.sessions:
            return None
        if name is None:
            return self.sessions[-1]
        return next((s for s in self.sessions if s.name == name), None)

    def lords(self, s: Session) -> dict[str, Any]:
        """Every member of the House of Lords in session ``s``, with their counts for it, by name."""
        self.ensure()
        rows = self.con.execute("""
            WITH m AS (
              SELECT person_id, min(start) AS joined, max("end") AS left_on,
                     arg_max(party_name, start) AS party
              FROM ref_memberships WHERE house = 'lords' AND start <= ? AND "end" >= ?
              GROUP BY person_id),
            c AS (SELECT person_id, kind, sum(n) AS n FROM activity_counts WHERE session = ? GROUP BY ALL)
            SELECT m.person_id, (SELECT arg_max(n.name, n.start) FROM ref_names n WHERE n.person_id = m.person_id),
                   m.party, m.joined, m.left_on,
                   coalesce(max(c.n) FILTER (WHERE c.kind = 'votes'), 0),
                   coalesce(max(c.n) FILTER (WHERE c.kind = 'spoken'), 0),
                   coalesce(max(c.n) FILTER (WHERE c.kind = 'written_questions'), 0)
            FROM m LEFT JOIN c ON c.person_id = m.person_id
            GROUP BY ALL""", [s.to_day, s.from_day, s.name]).fetchall()
        from hansard.people import person_number, slug

        empty = self._row(s, {"lords"}, {})
        members = []
        for pid, name, party, joined, left_on, votes, spoken, written in rows:
            number = person_number(pid)
            if not number or not name:
                continue
            member: dict[str, Any] = {"number": number, "name": name, "slug": slug(name), "party": party}
            if joined > s.from_day:
                member["joined"] = joined.isoformat()
            if left_on < min(s.to_day, OPEN) and left_on != OPEN:
                member["left"] = left_on.isoformat()
            for kind, n in (("votes", votes), ("spoken", spoken), ("written_questions", written)):
                member[kind] = None if empty[kind] is None else int(n)
            members.append(member)
        members.sort(key=lambda m: m["name"])
        return {**s.to_dict(), "from": empty.get("from", {}), "members": members,
                "sessions": [x.name for x in reversed(self.sessions)], "definitions": DEFINITIONS,
                "coverage": self._coverage_text()}

    def _coverage_text(self) -> dict[str, dict[str, str]]:
        return {kind: {h: d.isoformat() for h, d in by_house.items()} for kind, by_house in self.coverage.items()}
