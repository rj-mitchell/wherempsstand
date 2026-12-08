"""Whip reports from TheyWorkForYou Votes: collecting them a slice at a time, and what they change."""

from __future__ import annotations

import json

import duckdb
import httpx

from hansard.sources.whips import refresh, reports, whip_text
from hansard.votes import division_text, free_parties, party_key


def write_divisions(path):
    duckdb.connect().execute(f"""COPY (SELECT * FROM (VALUES
        ('g/1', 'commons', DATE '2025-06-20', 245), ('g/2', 'commons', DATE '2024-01-10', 12),
        ('g/3', 'lords', DATE '2023-03-01', 7), ('g/4', 'scotland', DATE '2025-01-01', 1))
        AS t(source_gid, chamber, division_date, division_number)) TO '{path}' (FORMAT parquet)""")


FREE = [{"party": "Labour", "whip_direction": "free", "whip_priority": "free"},
        {"party": "Conservative", "whip_direction": "against", "whip_priority": "three_line"}]


def test_checks_newest_first_then_weekly(tmp_path):
    parquet = tmp_path / "divisions.parquet"
    write_divisions(parquet)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.endswith("/2025-06-20/245.json"):
            return httpx.Response(200, json={"whip_reports": FREE})
        return httpx.Response(200, json={"whip_reports": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    path = tmp_path / "whips.json"
    out = refresh(path, parquet, per_run=2, client=client, sleep=lambda _s: None)
    assert out["checked"] == 2 and out["still_unchecked"] == 1 and out["votes_with_reports"] == 1
    assert seen == ["/decisions/division/commons/2025-06-20/245.json", "/decisions/division/commons/2024-01-10/12.json"]
    assert "scotland" not in json.dumps(seen), "Westminster only"
    refresh(path, parquet, per_run=2, client=client, sleep=lambda _s: None)
    assert seen[2].startswith("/decisions/division/lords/"), "every update until all are checked once"
    assert not refresh(path, parquet, client=client, sleep=lambda _s: None)["updated"], "then weekly"
    assert reports(path)["g/1"][0] == {"party": "Labour", "direction": "free", "priority": "free"}


def test_wording_and_free_votes_are_not_rebellions():
    found = [{"party": "Labour", "direction": "free", "priority": "free"},
             {"party": "Conservative", "direction": "against", "priority": "three_line"}]
    assert whip_text(found) == "Labour: a free vote; Conservative: told to vote against (three line whip)"
    vt = {"kind": "other", "whips": found, "whip_text": whip_text(found)}
    assert free_parties(vt) == {"labour"} and party_key("SNP") == "scottishnationalparty"
    d = {"house": "commons", "number": 245, "date": "2025-06-20", "major_heading": "Assisted Dying",
         "minor_heading": None, "ayes": 314, "noes": 291, "vote_type": vt, "scope_note": "all members",
         "party_votes": {"Labour": {"aye": 200, "no": 150}},
         "rebels": [{"name": "A Member", "party": "Labour", "constituency": "Somewhere", "vote": "no",
                     "majority": "aye"},
                    {"name": "B Member", "party": "Conservative", "constituency": "Elsewhere", "vote": "aye",
                     "majority": "no"}]}
    text = " ".join(division_text(d))
    assert "as reported by TheyWorkForYou Votes: Labour: a free vote" in text
    assert "unlike most of their party (aye), in a free vote for the Labour" in text
    assert "against the Conservative majority (no)" in text


# The names TheyWorkForYou Votes gives parties in its whip reports, as on the free vote on assisted dying
# (Commons division 245, 20 June 2025), and the party each is in parlparse.
TWFY_NAMES = {"Labour": "labour", "Conservative": "conservative", "Liberal Democrat": "liberal-democrat",
              "UUP": "uup", "Independent": "independent", "Plaid Cymru": "plaid-cymru",
              "Labour/Co-operative": "labourco-operative", "DUP": "dup",
              "Social Democratic and Labour Party": "social-democratic-and-labour-party", "Alliance": "alliance",
              "Green": "green", "Traditional Unionist Voice": "traditional-unionist-voice", "Reform UK": "reform",
              "SNP": "scottish-national-party", "Sinn Féin": "sinn-fein"}


def test_every_party_id_matches_its_names():
    """A free vote reported for "Reform UK" must reach a member whose parlparse party is "reform" (the audit of
    7 December 2026, A-01): every party in the reference data has the same key under its id and its name, and every
    name TheyWorkForYou Votes uses has the key of its parlparse id."""
    from pathlib import Path

    people = json.loads((Path(__file__).parent / "fixtures" / "members" / "people.json").read_text())
    parties = [o for o in people["organizations"] if o.get("classification") == "party"]
    assert len(parties) > 40
    for org in parties:
        assert party_key(org["id"]) == party_key(org["name"]), org
    for name, pid in TWFY_NAMES.items():
        assert party_key(name) == party_key(pid), name
    assert party_key("Labour/Co-operative") == party_key("labour")


def test_a_reported_free_vote_is_not_against_the_party():
    from hansard.timeline import not_against_free_votes

    vt = {"kind": "other", "whips": [{"party": "Reform UK", "direction": "free", "priority": "free"}]}
    votes = [{"division_id": "d245", "against_party": True, "whip_group": "reform", "vote_type": vt},
             {"division_id": "d244", "against_party": True, "whip_group": "reform"},  # no report: never inferred
             {"division_id": "d1", "against_party": True, "whip_group": "labour", "vote_type": vt}]
    not_against_free_votes(votes)
    assert votes[0]["against_party"] is False and votes[0]["free_vote"] is True
    assert votes[1]["against_party"] is True and votes[2]["against_party"] is True
    assert all("whip_group" not in v for v in votes)


def test_each_side_is_said_on_the_lines_that_count_by_side():
    """Commons division 91 of 20 October 2021: the card said what an aye meant, but the party counts and the rebels
    under it did not, and a briefing put 22 Conservative MPs on the wrong side (the overnight audit of December
    2026, MPS-02). Each of those lines now carries each side's meaning in the card's own words."""
    from hansard.votes import side_meanings

    vt = {"kind": "lords_amendment_amendment", "question": "Amendment (a) to Lords amendment 45, moved by Rebecca "
          "Pow: That the amendment be made", "aye_means": "against requiring improved sewerage.",
          "no_means": "for requiring improved sewerage.", "label": "Amendment to a Lords amendment", "note": "N"}
    d = {"house": "commons", "number": 91, "date": "2021-10-20", "major_heading": "Environment Bill",
         "minor_heading": "Lords amendment 45", "ayes": 268, "noes": 204, "vote_type": vt, "scope_note": "all members",
         "party_votes": {"Conservative": {"aye": 265, "no": 22}},
         "rebels": [{"name": "A Member", "party": "Conservative", "constituency": "Somewhere", "vote": "no",
                     "majority": "aye"}]}
    blocks = division_text(d)
    sides = "voting aye: against requiring improved sewerage; voting no: for requiring improved sewerage"
    assert f"Votes by party (all members; {sides}): Conservative: 265 aye, 22 no." in blocks
    assert any(b.startswith(f"Members voting against their own party's majority (all members; {sides}): A Member")
               for b in blocks)
    assert "Amendment (a) to Lords amendment 45, moved by Rebecca Pow" in " ".join(blocks)
    # with no description, the question put says what an aye was for; with neither, nothing is said
    assert side_meanings({"kind": "amendment", "question": "That the amendment be made"}) == (
        "voting aye: for the question put, That the amendment be made; voting no: against it")
    assert side_meanings({"kind": "other", "question": ""}) == "" and side_meanings(None) == ""
