"""Members' votes, spoken contributions and written questions, counted by session, and the sortable list of the
Lords (the research plan of 8 December 2026, M6; docs/DECISIONS.md, 93)."""

from __future__ import annotations

import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from hansard.people import People
from hansard.sources.sessions import OPEN, SNAPSHOT, load, parse, refresh, session_name
from tests.conftest import BENN, CAMERON

from .test_api import make_app


@pytest.fixture(scope="module")
def people(indexed_settings):
    from hansard.reference.profiles import ProfileResolver

    return People(indexed_settings, ProfileResolver(indexed_settings.reference_dir), today=date(2026, 10, 10))


def test_sessions_are_named_as_parliament_names_them():
    assert session_name("2024-26") == "2024–26"
    assert session_name("1999-00") == "1999–2000"
    assert session_name("2019-19") == "2019"


def test_days_between_sessions_count_in_the_one_that_follows(tmp_path):
    sessions = load(None, today=date(2026, 10, 10))  # the copy saved with the code
    assert sessions[0].name == "1997–98" and sessions[0].from_day == date(1997, 5, 1)
    for before, after in zip(sessions, sessions[1:], strict=False):
        assert (after.from_day - before.to_day).days == 1  # every day is in exactly one session
    # the 2017 general election's Parliament met on 13 June, a week before the State Opening
    s2017 = next(s for s in sessions if s.name == "2017–19")
    assert s2017.from_day <= date(2017, 6, 13) <= s2017.to_day and s2017.start == date(2017, 6, 21)
    # the session still running has no end, whatever end Parliament's calendar expects for it
    assert sessions[-1].end is None and sessions[-1].to_day == OPEN


def test_the_list_is_read_again_and_the_last_good_copy_kept(tmp_path):
    found = json.loads(SNAPSHOT.read_text())
    raw = [{"CommonsDescription": s["session"].replace("–", "-"), "StartDate": s["start"] + "T00:00:00",
            "EndDate": (s["end"] + "T23:59:59") if s["end"] else None} for s in found]
    raw.insert(0, {"CommonsDescription": "1991-92", "StartDate": "1991-10-31T00:00:00",
                   "EndDate": "1992-03-16T23:59:59"})  # before the record: left out
    assert [s["start"] for s in parse(raw)] == [s["start"] for s in found]
    path = tmp_path / "sessions.json"
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=raw)))
    assert refresh(path, client=client)["sessions"] == len(found)
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(httpx.HTTPError):
        refresh(path, client=failing)
    assert len(json.loads(path.read_text())) == len(found)  # kept


def _expected(people, person_id: str) -> dict[str, int]:
    con = people.con
    xml = [r[0] for r in con.execute("SELECT xml_id FROM ref_person_ids WHERE person_id = ?", [person_id]).fetchall()]
    spoken = con.execute("""SELECT count(*) FROM records WHERE list_contains(?, xml_person_id) AND record_type = 'speech'
                            AND source IN ('debates', 'lordspages', 'westminhall', 'standing')""", [xml]).fetchone()[0]
    written = con.execute("""SELECT count(DISTINCT record_id) FROM records WHERE list_contains(?, xml_person_id)
                             AND record_type = 'question' AND source IN ('wrans', 'lordswrans')""", [xml]).fetchone()[0]
    votes = con.execute("""SELECT count(DISTINCT division_id) FROM votes WHERE list_contains(?, xml_person_id)
                           AND vote IN ('aye', 'no')""", [xml]).fetchone()[0]
    return {"spoken": spoken, "written_questions": written, "votes": votes}


@pytest.mark.parametrize("member", [BENN, CAMERON, "uk.org.publicwhip/person/25687"])
def test_every_contribution_vote_and_question_is_counted_once_in_its_session(people, member):
    rows = people.activity.for_person(member)["sessions"]
    assert rows and [r["start"] for r in rows] == sorted((r["start"] for r in rows), reverse=True)
    expected = _expected(people, member)
    for kind, n in expected.items():
        assert sum(r[kind] or 0 for r in rows) == n, kind


def test_a_session_before_the_record_has_no_count_not_a_zero(people):
    # the fixtures hold Lords votes only from December 2025, so a peer's earlier sessions have no count of votes
    rows = people.activity.for_person(CAMERON)["sessions"]
    first_lords_vote = people.activity.coverage["votes"]["lords"]
    for r in rows:
        if r["houses"] == ["lords"] and date.fromisoformat(r["end"] or "9999-12-31") < first_lords_vote:
            assert r["votes"] is None
    started = next(r for r in rows if r["start"] <= first_lords_vote.isoformat() <= (r["end"] or "9999"))
    assert started["from"]["votes"] == first_lords_vote.isoformat()


def test_the_lords_list_has_every_peer_of_the_session_with_the_same_counts(people):
    act = people.activity
    current = act.session(None)
    d = act.lords(current)
    assert d["session"] == current.name and d["members"] and d["definitions"]["votes"].startswith("Votes:")
    names = [m["name"] for m in d["members"]]
    assert names == sorted(names)
    for m in d["members"][:10]:
        pid = people.resolve(m["number"])
        mine = next(r for r in act.for_person(pid)["sessions"] if r["session"] == current.name)
        assert all(m[k] == mine[k] for k in ("votes", "spoken", "written_questions"))
    assert act.session("1066–67") is None


def test_the_pages_and_the_api(indexed_settings, tmp_path):
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False, pages=True)
    client = TestClient(app)
    body = client.get("/api/people/10669?part=activity").json()
    assert body["sessions"]["sessions"] and "definitions" in body["sessions"]
    lords = client.get("/api/lords").json()
    assert lords["members"] and lords["session"] == lords["sessions"][0]
    older = lords["sessions"][1]
    assert client.get(f"/api/lords?session={older.replace('–', '-')}").json()["session"] == older
    assert client.get("/api/lords?session=1066-67").status_code == 404
    page = client.get("/people/lords")
    assert page.status_code == 200 and "data-sortable" in page.text and 'data-sort-type="number"' in page.text
    assert f"{lords['session']} session | Where MPs Stand</title>" in page.text
    text = page.text.lower()
    for word in ("silent", "inactive", "lazy", "busiest", "most active", "least active"):
        assert word not in text, word  # plain counts, never a label
    assert "votes: divisions in which they voted aye or no" in text and "written questions: the written" in text
    assert "/people/lords/" + older.replace("–", "-") in page.text
    assert client.get("/people/lords/" + older.replace("–", "-")).status_code == 200
    now = client.get("/people/lords/" + lords["session"].replace("–", "-"), follow_redirects=False)
    assert now.status_code == 301 and now.headers["location"] == "/people/lords"
    assert client.get("/people/lords/nonsense").status_code == 404
    assert client.get("/people/lords/1066-67").status_code == 404
    assert "/people/lords</loc>" in client.get("/sitemap-people.xml").text
    # a member's page, as the server writes it, once the counts have been worked out
    person = client.get("/people/10669/hilary-benn").text
    assert "By session" in person and "Spoken contributions" in person
