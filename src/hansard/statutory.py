"""A page for each statutory instrument (docs/DECISIONS.md, 94; the research plan of 8 December 2026, M7).

From Parliament's statutory instruments data (``sources/statutory.py``): the procedure it was laid under, who laid
it, the Acts it is made under, when it was made, laid and comes into force, and the steps of its passage through
Parliament, each linked to Parliament's own papers. Any debate in the record here is linked to its page, and any
division on it to the division's page (decision 88), found in the stored record by the day and the instrument's
name. A link to the instrument on legislation.gov.uk. No AI.

Decisions taken without a vote ("on the nod": a question put and agreed, an instrument approved, a motion withdrawn)
are left out, as the research plan of 8 December 2026 decided: the page shows the procedure, its debates and any
division, and says where the rest is recorded.
"""

from __future__ import annotations

import re
import threading
from datetime import date, timedelta
from typing import Any

from wts_core.adapters.duckdb import shared

from hansard.config import Settings
from hansard.debates import debate_path, division_path, slug
from hansard.sources.statutory import StatutoryStore
from hansard.store.parquet import attach_store

STORE_FILE = "statutory_instruments.sqlite"
SINCE = date(2015, 1, 1)  # divisions looked at for instruments: Parliament's data on instruments starts later
FIRST, LAST = 3, 6  # of what was said under a division's heading before it: the first (the motion) and the last

# What each procedure means, in fixed words (the site's, not AI's), for the procedures most instruments follow
PROCEDURES = {
    "Made negative": "Made negative procedure: the instrument becomes law when it is made, and either House can "
                     "annul it within 40 days of its being laid (a “prayer” against it).",
    "Draft negative": "Draft negative procedure: the instrument is laid in draft, and it can be made unless either "
                      "House resolves against it within 40 days.",
    "Draft affirmative": "Draft affirmative procedure: the instrument is laid in draft, and it can be made only once "
                         "Parliament approves it (both Houses, or the Commons alone for some financial instruments).",
    "Made affirmative": "Made affirmative procedure: the instrument becomes law when it is made, but it lapses unless "
                        "Parliament approves it within the time the Act sets (often 28 or 40 days).",
}
# steps that are decisions taken without a vote, or the questions that lead to them: left out (see above)
DECISION = re.compile(r"\b(approved|agreed|put|deferred|withdrawn|rejected|negatived|not moved|annulled|lapsed|"
                      r"not approved|disagreed)\b", re.I)
DEBATE = re.compile(r"\bdebate\b", re.I)
NOT_SHOWN = ("Decisions taken without a vote, such as a motion agreed or an instrument approved without a division, "
             "are not shown here; Parliament’s statutory instruments tracker and the Votes and Proceedings record "
             "them.")


def core(name: str | None) -> str:
    """An instrument's name or a debate's heading as compared: lower case, letters and figures only, without
    "Draft" (a draft instrument is debated under its name with or without it)."""
    n = (name or "").lower()
    n = re.sub(r"\bdraft\b", " ", n)
    return re.sub(r"[^a-z0-9]+", "", n)


def same_subject(name: str, heading: str | None) -> bool:
    a, b = core(name), core(heading)
    if not a or not b:
        return False
    return a == b or a in b or (b in a and len(b) >= 30)


def instrument_path(iid: str, name: str) -> str:
    return f"/statutory-instruments/{iid}/{slug(name) or 'instrument'}"


def number_text(i: dict[str, Any]) -> str | None:
    """"SI 2026/1280", where the instrument has a number (a draft has none until it is made)."""
    if i.get("number") and i.get("year"):
        return f"{i.get('prefix') or 'SI'} {i['year']}/{i['number']}"
    return None


class StatutoryInstruments:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.store = StatutoryStore(settings.data_dir / STORE_FILE)
        self.con = shared()
        self.stores = set(attach_store(self.con, settings.parquet_dir))
        self._lock = threading.Lock()
        self._index: list[dict[str, Any]] = []
        self._index_version: Any = None

    def years(self) -> list[str]:
        return self.store.years()

    def listing(self, year: str | None = None) -> list[dict[str, Any]]:
        rows = self.store.listing(year)
        for r in rows:
            r["path"] = instrument_path(r["id"], r["name"])
            r["si_number"] = number_text(r)
        return rows

    def get(self, iid: str) -> dict[str, Any] | None:
        i = self.store.get(iid)
        if i is None:
            return None
        detail = i.get("detail") or {}
        items = sorted(i.get("items") or [], key=lambda b: (str(b.get("itemDate") or ""), b.get("sequence") or 0))
        steps, debates = [], []
        for b in items:
            day = str(b.get("itemDate") or "")[:10] or None
            houses = [h for h in b.get("houses") or [] if h in ("Commons", "Lords")]
            names = [str(s) for s in b.get("steps") or [] if s]
            shown = [s for s in names if not DECISION.search(s) and s != "Instrument created"]
            if not shown:
                continue
            link = b.get("link") if str(b.get("link") or "").startswith("https://") else None
            steps.append({"date": day, "houses": houses, "steps": shown, "link": link})
            for s in shown:
                if DEBATE.search(s):
                    debates.append({"date": day, "houses": houses, "step": s, "hansard": link,
                                    "path": self._debate(day, houses, i["name"])})
        laid = [d for d in (i.get("commons_laid"), i.get("lords_laid"), i.get("made")) if d]
        last = max([d for d in (s["date"] for s in steps) if d] + laid, default=None)
        divisions = self._divisions(min(laid) if laid else None, last, i["name"])
        made_item = next((b for b in reversed(items) if any("Instrument made" in str(s) for s in b.get("steps") or [])),
                         None)
        made_link = str((made_item or {}).get("link") or "")
        made_link = made_link if made_link.startswith("https://www.legislation.gov.uk/") else None
        # a draft takes its number when it is made: the made instrument's address on legislation.gov.uk gives it
        si_number, made = number_text(i), i.get("made")
        made_as = re.match(r"https://www\.legislation\.gov\.uk/uksi/(\d{4})/(\d+)\b", made_link or "")
        if not si_number and made_as:
            si_number = f"SI {made_as.group(1)}/{made_as.group(2)}"
        if not made and made_item is not None:
            made = str(made_item.get("itemDate") or "")[:10] or None
        link = detail.get("link") if str(detail.get("link") or "").startswith("https://www.legislation.gov.uk/") \
            else None
        body = detail.get("layingBody") or {}
        related = [x for x in (detail.get("precededByInstrument"), detail.get("followedByInstrument")) if x]
        names = self.store.names([str(r.get("id") if isinstance(r, dict) else r) for r in related])
        return {
            "id": i["id"], "name": i["name"], "path": instrument_path(i["id"], i["name"]),
            "si_number": si_number, "procedure": i.get("procedure"),
            "procedure_note": PROCEDURES.get(i.get("procedure") or ""),
            "laid_by": body.get("name") if isinstance(body, dict) else None,
            "acts": [a.get("name") for a in detail.get("enablingActs") or [] if isinstance(a, dict) and a.get("name")],
            "made": made, "commons_laid": i.get("commons_laid"), "lords_laid": i.get("lords_laid"),
            "in_force": _day(detail.get("paperComingIntoForceDate")),
            "in_force_note": detail.get("paperComingIntoForceNote") or None,
            "steps": steps, "debates": debates, "divisions": divisions,
            "legislation": link, "legislation_made": made_link if made_link and made_link != link else None,
            "preceded_by": self._related(detail.get("precededByInstrument"), names),
            "followed_by": self._related(detail.get("followedByInstrument"), names),
            "fetched": i.get("fetched"), "not_shown": NOT_SHOWN,
        }

    @staticmethod
    def _related(ref: Any, names: dict[str, str]) -> dict[str, str] | None:
        rid = str(ref.get("id") if isinstance(ref, dict) else ref or "")
        if rid and rid in names:
            return {"name": names[rid], "path": instrument_path(rid, names[rid])}
        return None

    def _debate(self, day: str | None, houses: list[str], name: str) -> str | None:
        """The debate's page here, where the record has a debate of that day under the instrument's name."""
        if not day or "records" not in self.stores:
            return None
        sources = [s for h, s in (("Commons", "debates"), ("Lords", "lordspages"), ("Commons", "westminhall"))
                   if h in houses]
        if not sources:
            return None
        try:
            on = date.fromisoformat(day)
        except ValueError:
            return None
        with self._lock:
            rows = self.con.execute(
                f"SELECT DISTINCT source, major_heading, minor_heading FROM records WHERE year = {on.year} "
                "AND date = ? AND list_contains(?, source)", [on, sources]).fetchall()
        for source, major, minor in rows:
            if same_subject(name, minor) or (not minor and same_subject(name, major)):
                return debate_path(source, on, major, minor)
            if same_subject(name, major):
                return debate_path(source, on, major, minor)
        return None

    def _division_index(self) -> list[dict[str, Any]]:
        """Every division since ``SINCE`` with what was said under its heading before it (``contexts``), worked out
        once whenever the record changes."""
        if not {"divisions", "records"} <= self.stores:
            return []
        with self._lock:
            version = self.con.execute("SELECT count(*), max(date) FROM divisions").fetchone()
            if version == self._index_version:
                return self._index
            divisions = self.con.execute("""
                SELECT division_id, house, date, number, major_heading, minor_heading, ayes, noes FROM divisions
                WHERE date >= ? AND number IS NOT NULL""", [SINCE]).fetchall()
            # only what can name the question: the procedural lines (the question put, a Lords motion "Moved by")
            # and speeches that move a motion, and only the start of each
            records = self.con.execute(f"""
                SELECT r.record_id, r.date, r.source, r.major_heading, r.minor_heading, left(r.text, 600)
                FROM records r JOIN (
                    SELECT DISTINCT date, CASE WHEN house = 'commons' THEN 'debates' ELSE 'lordspages' END AS source,
                           coalesce(major_heading, '') AS major, coalesce(minor_heading, '') AS minor
                    FROM divisions WHERE date >= ?) d
                  ON r.date = d.date AND r.source = d.source AND coalesce(r.major_heading, '') = d.major
                 AND coalesce(r.minor_heading, '') = d.minor
                WHERE r.year >= {SINCE.year} AND r.date >= ? AND r.source IN ('debates', 'lordspages')
                  AND (r.record_type = 'procedural' OR left(r.text, 300) ILIKE '%move%')""",
                                           [SINCE, SINCE]).fetchall()
            self._index = contexts(divisions, records)
            self._index_version = version
            return self._index

    def _divisions(self, first: str | None, last: str | None, name: str) -> list[dict[str, Any]]:
        """Divisions in the record on the instrument: between its laying (or making) and ten days after its last
        step (a deferred division is held days after the debate), under a heading that names it, or after words
        under its heading that name it (the motion moved, or the question put on a deferred division, whose heading
        is often only the Act it is made under)."""
        if not first:
            return []
        try:
            start = date.fromisoformat(first)
            end = date.fromisoformat(last or first) + timedelta(days=10)
        except ValueError:
            return []
        wanted = core(name)
        out = []
        for d in self._division_index():
            if not start <= d["day"] <= end:
                continue
            if not (same_subject(name, d["minor"]) or same_subject(name, d["major"]) or wanted in d["context"]):
                continue
            out.append({"house": d["house"], "date": d["day"].isoformat(), "number": d["number"],
                        "title": ": ".join(x for x in (d["major"], d["minor"]) if x), "ayes": d["ayes"],
                        "noes": d["noes"], "path": division_path(d["house"], d["day"], d["number"])})
        return out


def _order(record_id: str) -> tuple[str, int, int]:
    """Where a record or division stands in its day's file: "…/2026-10-14c.422.3" is column 422, item 3."""
    m = re.search(r"/(\d{4}-\d{2}-\d{2})[a-z]?\.(\d+)\.(\d+)$", record_id or "")
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else ("", 0, 0)


def contexts(divisions: list[tuple], records: list[tuple]) -> list[dict[str, Any]]:
    """Each division (``division_id, house, date, number, major, minor, ayes, noes``) with the words said under its
    heading since the division before it under that heading (``record_id, date, source, major, minor, text``): the
    first few, where a motion is moved, and the last few, where a deferred division's question is put, compared as
    ``core`` text."""
    by_heading: dict[tuple, list[tuple[tuple, str]]] = {}
    for rid, day, source, major, minor, text in records:
        by_heading.setdefault((day, source, major or "", minor or ""), []).append((_order(rid), text or ""))
    for items in by_heading.values():
        items.sort(key=lambda x: x[0])
    divs = sorted(divisions, key=lambda d: (d[2], d[1], _order(d[0])))
    previous: dict[tuple, tuple] = {}
    out = []
    for did, house, day, number, major, minor, ayes, noes in divs:
        key = (day, "debates" if house == "commons" else "lordspages", major or "", minor or "")
        at = _order(did)
        since = previous.get(key, ("", -1, -1))
        window = [t for o, t in by_heading.get(key, []) if since < o < at]
        said = window[:FIRST] + window[max(FIRST, len(window) - LAST):]
        previous[key] = at
        out.append({"house": house, "day": day, "number": number, "major": major, "minor": minor, "ayes": ayes,
                    "noes": noes, "context": core(" ".join(said))})
    return out


def _day(value: Any) -> str | None:
    s = str(value or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None
