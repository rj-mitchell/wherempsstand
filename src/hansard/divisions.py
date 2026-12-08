"""Division pages: one vote, with how every member voted, by party on the day.

A division appears inside its debate's page; it also has an address of its own, /divisions/<house>/<day>/<number>
(docs/DECISIONS.md, 88): the question put and the kind of vote, the result, the counts and majority of each party,
who voted against their own party's majority (leaving out parties reported as giving a free vote, decision 79), every
member's vote with their party and seat on the day, and a link to what each of them said in the debate. Built from the
stored record (no AI).
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import date
from typing import Any

from wts_core.adapters.duckdb import shared

from hansard.config import Settings
from hansard.debates import Debates, debate_path, division_path, person_number, slug
from hansard.reference.profiles import attach_reference
from hansard.store.parquet import attach_store
from hansard.vote_types import vote_types
from hansard.votes import free_parties, party_key, side_meanings

HOUSES = {"commons": ("House of Commons", "debates", "MPs"), "lords": ("House of Lords", "lordspages", "peers")}

_VOTERS_SQL = """
WITH v AS (
    SELECT v.vote, v.teller, coalesce(pid.person_id, v.xml_person_id) AS person_id, v.date
    FROM votes v LEFT JOIN ref_person_ids pid ON pid.xml_id = v.xml_person_id
    WHERE v.division_id = ?
),
m AS (
    SELECT v.person_id, v.vote, bool_or(coalesce(v.teller, false)) AS teller,
           arg_max(struct_pack(party := mm.party_name, constituency := mm.constituency, party_id := mm.party_id),
                   mm.start) AS mem
    FROM v LEFT JOIN ref_memberships mm
      ON mm.person_id = v.person_id AND v.date BETWEEN mm.start AND mm."end"
    GROUP BY v.person_id, v.vote
)
SELECT m.person_id, m.vote, m.teller, m.mem.party, m.mem.constituency, p.whip_group,
       (SELECT arg_max(n.name, n.start) FROM ref_names n
         WHERE n.person_id = m.person_id AND ? BETWEEN n.start AND n."end") AS name
FROM m LEFT JOIN ref_parties p ON p.party_id = m.mem.party_id
"""


def tally(voters: list[dict[str, Any]], vt: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Each party's counts and the side most of its voting members took, and the members who voted against their own
    party's majority (the Public Whip definition, as ``votes.VoteFinder.summarise`` has it: a party of two or more
    voting members, by whip group, so Labour/Co-operative is Labour). Parties reported as giving a free vote are left
    out of the second list, and said so in the first."""
    free = free_parties(vt)
    groups: dict[str, list[dict[str, Any]]] = {}
    for v in voters:
        if v["whip_group"]:
            groups.setdefault(v["whip_group"], []).append(v)
    majority: dict[str, str | None] = {}
    for g, members in groups.items():
        ayes = sum(1 for m in members if m["vote"] == "aye")
        noes = sum(1 for m in members if m["vote"] == "no")
        majority[g] = None if len(members) < 2 or ayes == noes else ("aye" if ayes > noes else "no")
    parties: dict[str, dict[str, Any]] = {}
    for v in voters:
        name = v["party"] or "Party not recorded"
        p = parties.setdefault(name, {"party": name, "aye": 0, "no": 0, "majority": None, "free": False})
        if v["vote"] in ("aye", "no"):
            p[v["vote"]] += 1
        if v["whip_group"]:
            p["majority"] = majority.get(v["whip_group"])
        p["free"] = p["free"] or party_key(name) in free or party_key(v["whip_group"]) in free
    rebels = sorted(
        ({**v, "majority": majority[v["whip_group"]]} for v in voters
         if v["whip_group"] and majority.get(v["whip_group"]) and v["vote"] in ("aye", "no")
         and v["vote"] != majority[v["whip_group"]]
         and party_key(v["party"]) not in free and party_key(v["whip_group"]) not in free),
        key=lambda v: (v["party"] or "", v["name"] or ""))
    return sorted(parties.values(), key=lambda p: (-(p["aye"] + p["no"]), p["party"])), rebels


class Divisions:
    def __init__(self, settings: Settings, debates: Debates | None = None):
        self.settings = settings
        self.con = shared()
        attach_reference(self.con, settings.reference_dir)
        self.stores = set(attach_store(self.con, settings.parquet_dir))
        self.debates = debates
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple, dict[str, Any] | None] = OrderedDict()
        self._listings: dict[tuple[str, int], list[tuple[str, str]]] = {}

    def years(self) -> list[int]:
        """The years the record has divisions for, newest first."""
        if not {"divisions", "votes"} <= self.stores:
            return []
        with self._lock:
            rows = self.con.execute("SELECT DISTINCT year(date) FROM divisions").fetchall()
        return sorted((int(y) for (y,) in rows if y), reverse=True)

    def listing(self, year: int, version: Any = None) -> list[tuple[str, str]]:
        """(address, day) of every division of ``year``, in date order, for the sitemap."""
        key = (str(version), year)
        with self._lock:
            if key in self._listings:
                return self._listings[key]
        if "divisions" not in self.stores:
            return []
        with self._lock:
            rows = self.con.execute("SELECT DISTINCT house, date, number FROM divisions WHERE year(date) = ? "
                                    "ORDER BY date, house, number", [year]).fetchall()
        out = [(division_path(h, d, n), d.isoformat()) for h, d, n in rows if h in HOUSES and n is not None]
        with self._lock:
            self._listings = {k: v for k, v in self._listings.items() if k[0] == key[0]}
            self._listings[key] = out
        return out

    def get(self, house: str, day: str, number: int, version: Any = None) -> dict[str, Any] | None:
        key = (str(version), house, day, number)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        out = self._build(house, day, number)
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > 200:
                self._cache.popitem(last=False)
        return out

    def _build(self, house: str, day: str, number: int) -> dict[str, Any] | None:
        if house not in HOUSES or not {"divisions", "votes"} <= self.stores:
            return None
        try:
            on = date.fromisoformat(day)
        except ValueError:
            return None
        with self._lock:
            rel = self.con.execute("SELECT * FROM divisions WHERE house = ? AND date = ? AND number = ? "
                                   "ORDER BY division_id LIMIT 1", [house, on, number])
            row = rel.fetchone()
            cols = [c[0] for c in rel.description]
        if row is None:
            return None
        div = dict(zip(cols, row, strict=True))
        with self._lock:
            rows = self.con.execute(_VOTERS_SQL, [div["division_id"], on]).fetchall()
        voters = [dict(zip(["person_id", "vote", "teller", "party", "constituency", "whip_group", "name"], r,
                           strict=True)) for r in rows]
        vt = vote_types(self.settings).get(div["division_id"])
        parties, rebels = tally(voters, vt)
        house_name, source, members = HOUSES[house]
        title = div["major_heading"] or div["minor_heading"] or "A division"
        debate = debate_path(source, on, div["major_heading"], div["minor_heading"])
        spoke = self._who_spoke(on, house, title) if debate else None
        if spoke is None:
            debate, spoke = None, {}
        for v in voters:
            n = person_number(v["person_id"] or "")
            v["number"] = n
            v["slug"] = slug(v["name"] or "") if n else None
            v["spoke"] = f"{debate}#{spoke[n]}" if debate and n in spoke else None
        voters.sort(key=lambda v: (v["vote"] or "", (v["name"] or "").split(" ")[-1], v["name"] or ""))
        return {
            "division_id": div["division_id"], "house": house, "house_name": house_name, "members": members,
            "number": div["number"], "date": on.isoformat(), "title": title,
            "subtitle": div["minor_heading"] if div["major_heading"] and div["minor_heading"] else None,
            "ayes": div["ayes"], "noes": div["noes"], "official_url": div["official_url"],
            "twfy_url": div["twfy_url"], "debate_path": debate,
            "path": division_path(house, on, div["number"]), "vote_type": vt, "sides": side_meanings(vt),
            "parties": parties, "rebels": rebels, "voters": voters,
            "tellers": [v for v in voters if v["teller"]],
        }

    def _who_spoke(self, on: date, house: str, title: str) -> dict[int, str] | None:
        """Each member's first contribution in the division's debate (person number -> anchor); None when the debate
        has no page."""
        debates = self.debates or Debates(self.settings)
        self.debates = debates
        d = debates.get(on.isoformat(), house, slug(title))
        if d is None:
            return None
        out: dict[int, str] = {}
        for item in d.get("items") or []:
            n = (item.get("speaker") or {}).get("number") if item.get("kind") == "said" else None
            if n and n not in out:
                out[n] = item["id"]
        return out
