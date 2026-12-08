"""MP and peer pages, Your MP by postcode, and the people API."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from hansard.people import People, slug
from tests.conftest import BENN, CAMERON

from .test_api import make_app


@pytest.fixture(scope="module")
def people(indexed_settings):
    from hansard.reference.profiles import ProfileResolver

    return People(indexed_settings, ProfileResolver(indexed_settings.reference_dir), today=date(2026, 10, 10))


def test_page_has_roles_seats_and_majorities(people):
    page = people.page(BENN)
    assert page["name"] == "Hilary Benn" and page["number"] == 10669 and page["slug"] == "hilary-benn"
    assert page["status"].startswith("MP for Leeds South")
    leeds_central = next(s for s in page["seats"] if s["constituency"] == "Leeds Central" and s["results"])
    assert leeds_central["results"][0]["election"] == "2019 general election"
    assert any("Northern Ireland" in o["title"] for o in page["offices"])


def test_former_mp_now_a_peer(people):
    page = people.page(CAMERON)
    assert page["name"] == "Lord Cameron of Chipping Norton" and "David Cameron" in page["other_names"]
    assert any(m["house"] == "lords" for m in page["memberships"])


def test_contributions_and_voting_record(people):
    pid = people.resolve(10669)
    assert pid == BENN
    contributions = people.contributions(pid)
    assert all(c["date"] and c["twfy_url"] for c in contributions)
    voting = people.voting(BENN)
    assert voting is None or (voting["votes"] >= voting["rebellions"] >= 0 and "free votes" in voting["method"])


def test_what_a_member_speaks_about_most(people):
    out = people.topics(BENN)
    assert set(out) == {"topics", "since", "until"}
    for t in out["topics"]:
        assert t["days"] >= 2 and t["subject"].lower() not in {"engagements", "business of the house"}
    days = [t["days"] for t in out["topics"]]
    assert days == sorted(days, reverse=True)


def test_routine_subjects_are_left_out():
    import re

    from hansard.people import ROUTINE_SUBJECTS

    for s in ("Engagements", "Topical Questions", "Business of the House", "Point of Order", "Prime Minister",
              "Members: Correspondence"):
        assert re.search(ROUTINE_SUBJECTS, s.lower())
    for s in ("Onshore Wind", "Northern Ireland Troubles (Legacy and Reconciliation) Bill", "Business Rates"):
        assert not re.search(ROUTINE_SUBJECTS, s.lower())


def test_search_and_slug(people):
    found = people.search("benn")
    assert any(p["number"] == 10669 for p in found)
    assert slug("Lord Cameron of Chipping Norton") == "lord-cameron-of-chipping-norton"


def test_postcode_finds_the_mp(people):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["searchText"] == "LS11 5DR"
        return httpx.Response(200, json={"items": [{"value": {"id": 4138, "name": "Leeds South", "currentRepresentation":
                                                              {"member": {"value": {"id": 413, "nameDisplayAs": "Hilary Benn"}}}}}]})

    found = people.by_postcode("ls115dr", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert found == {"postcode": "LS11 5DR", "constituency": "Leeds South", "name": "Hilary Benn", "number": 10669,
                     "slug": "hilary-benn"}
    with pytest.raises(ValueError):
        people.by_postcode("not a postcode")


def test_people_api_and_page(indexed_settings, tmp_path):
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False)
    client = TestClient(app)
    body = client.get("/api/people/10669").json()
    assert body["name"] == "Hilary Benn" and "contributions" in body and "voting" in body
    # the page loads in parts, the slower ones after who the member is
    core = client.get("/api/people/10669?part=core").json()
    assert core["name"] == "Hilary Benn" and "contributions" not in core and "interests" not in core
    assert "voting" in client.get("/api/people/10669?part=activity").json()
    assert "donations" in client.get("/api/people/10669?part=interests").json()
    more = client.get("/api/people/10669/contributions?offset=0&limit=1").json()
    assert len(more["contributions"]) <= 1 and isinstance(more["more"], bool)
    assert client.get("/api/people/99999999").status_code == 404
    assert any(p["number"] == 10669 for p in client.get("/api/people?q=benn").json()["people"])
    assert client.get("/api/postcode/xyz").status_code == 400
    page = client.get("/people/10669/hilary-benn")
    # in the words people search with (the research plan of 8 December 2026, M2)
    title = f"Hilary Benn, MP for {core['current']['constituency']}: votes, speeches and interests | Where MPs Stand"
    assert page.status_code == 200 and f"<title>{title}</title>" in page.text and core["page_title"] == title
    assert ("How Hilary Benn has voted, what they have said in Parliament, and their registered interests, including "
            "outside earnings and donations.") in page.text
    assert 'content="noindex"' not in page.text  # member pages are for search engines
    assert "/people/10669/hilary-benn" in client.get("/sitemap-people.xml").text
    # one address for each member: without the name, or with another, a permanent redirect to it
    for wrong in ("/people/10669", "/people/10669/benn", "/people/10669/hilary-benn-mp"):
        r = client.get(wrong, follow_redirects=False)
        assert r.status_code == 301 and r.headers["location"] == "/people/10669/hilary-benn", wrong
    assert client.get("/people/10669?x=1", follow_redirects=False).headers["location"] == \
        "/people/10669/hilary-benn?x=1"
    assert client.get("/people/10669/hilary-benn", follow_redirects=False).status_code == 200
    assert client.get("/people/99999999/nobody", follow_redirects=False).status_code == 404


def test_search_matches_every_word_and_former_members(people):
    # "hilary benn" and "benn hilary" both find him: each word may be anywhere in a name he has used or a seat held
    for q in ("hilary benn", "benn hilary", "benn leeds"):
        assert any(r["number"] == 10669 for r in people.search(q, current_only=False)), q
    assert not people.search("hilary nobodyatall", current_only=False)
    assert all("current" in r and "until" in r for r in people.search("benn", current_only=False))


def test_slight_interventions_are_not_listed_as_contributions():
    import duckdb

    from hansard.people import TRIVIAL_PATTERN, TRIVIAL_SQL

    con = duckdb.connect()

    def trivial(text: str) -> bool:
        return con.execute(f"SELECT {TRIVIAL_SQL.replace('text', '$1').replace('?', '$2')}",
                           [text, TRIVIAL_PATTERN]).fetchone()[0]

    assert trivial("Will the hon. Gentleman give way?")
    assert trivial("On a point of order, Madam Deputy Speaker.")
    assert trivial("I beg to move, That the Bill be now read a Second time.")
    assert not trivial("Does the Minister agree that bus services in rural areas are a lifeline for older people?")
    assert not trivial("I thank my right hon. Friend for giving way. Does he agree that the steel industry needs a "
                       "long-term plan for energy costs, as other countries have?")


def test_a_seat_does_not_claim_the_election_that_ended_it():
    from types import SimpleNamespace

    class Seats:
        def _seat_index(self):
            return {"reps": {"p": [(date(2005, 9, 29), date(2010, 5, 6), 1826, "Livingston")]},
                    "results": {1826: [
                        {"date": "2005-09-29", "general": False, "majority": 2680, "votes": 29477, "party": "Labour"},
                        {"date": "2010-05-06", "general": True, "majority": 10791, "votes": 48000, "party": "Labour"}]}}

    seats = People._seats(SimpleNamespace(resolver=Seats()), "p")
    assert [r["election"] for r in seats[0]["results"]] == ["2005 by-election"]


def test_the_speaker_and_sinn_fein_have_fixed_notes(people):
    """The audit of 7 December 2026 (A-06): fixed notes, not AI, for why the Chair and Sinn Féin MPs have few or no
    votes (docs/DECISIONS.md, 80)."""
    from hansard.people import SINN_FEIN_NOTE, member_notes

    hoyle = people.page("uk.org.publicwhip/person/10295")
    # Chairman of Ways and Means from 8 June 2010, then Speaker: one unbroken run in the Chair
    assert hoyle["notes"] == ["The Speaker and deputies vote only to break a tie; the votes here are from before "
                              "8 June 2010."]
    assert people.page(BENN)["notes"] == []
    sf = [{"house": "commons", "party_id": "sinn-fein", "start": "2017-06-09", "end": None}]
    assert member_notes(sf, []) == [SINN_FEIN_NOTE]
    left_the_chair = [{"house": "commons", "party_id": "labour", "start": "2010-05-06", "end": None}]
    assert member_notes(left_the_chair, [(date(2015, 6, 1), date(2017, 5, 3))]) == []
    retired_from_it = [{"house": "commons", "party_id": "speaker", "start": "2009-06-22", "end": "2019-11-04"}]
    assert member_notes(retired_from_it, [(date(2009, 6, 22), date(2019, 11, 4))])[0].endswith("22 June 2009.")


def test_a_tiny_majority_is_not_zero_per_cent():
    from hansard.rag.sources import majority_label
    from hansard.sources.elections import share_text

    assert share_text(0.0) == "under 0.1%" and share_text(0.1) == "0.1%" and share_text(11.8) == "11.8%"
    assert share_text(None) is None
    m = {"majority": 6, "pct": 0.0, "election": "2024 general election"}
    assert majority_label(m) == "majority 6 (under 0.1%) at the 2024 general election"


def test_a_step_in_a_bills_passage_is_not_a_subject():
    """The Lords' minor headings that name only an amendment or a motion give way to the bill's name (the audit of
    7 December 2026, A-17)."""
    import re

    from hansard.people import PROCEDURAL_HEADING

    for h in ("Amendment 12", "Amendments 1 to 5", "Amendment 3A", "Amendment to the Motion", "Motion to Regret",
              "Motion to Agree", "Motion A", "Motion C1"):
        assert re.search(PROCEDURAL_HEADING, h.lower()), h
    for h in ("Onshore Wind", "Amendments to the Immigration Rules", "Motion of No Confidence", "Moving Forward"):
        assert not re.search(PROCEDURAL_HEADING, h.lower()), h
