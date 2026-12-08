"""A page for each statutory instrument, from Parliament's statutory instruments data (the research plan of
8 December 2026, M7; docs/DECISIONS.md, 94)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from hansard.sources.statutory import API, StatutoryStore, sync
from hansard.statutory import STORE_FILE, StatutoryInstruments, contexts, core, same_subject

from .test_api import make_app

NAME = "Trade Unions (Right to Access Workplaces) Regulations 2026"


def listed(iid: str, name: str, laid: str | None = "2026-07-06", **more) -> dict:
    return {"id": iid, "name": name, "procedure": {"id": "H5YJQsK2", "name": "Draft affirmative"},
            "paperPrefix": "SI", "paperNumber": None, "paperYear": "2026", "paperMadeDate": None,
            "commonsLayingDate": f"{laid}T00:00:00" if laid else None,
            "lordsLayingDate": f"{laid}T00:00:00" if laid else None, **more}


DETAIL = {
    **listed("YS6GWjKx", NAME),
    "followedByInstrument": None, "precededByInstrument": {"id": "OLDer123"},
    "paperComingIntoForceDate": "2026-10-30T00:00:00", "paperComingIntoForceNote": None,
    "layingBody": {"id": "iOu7GKad", "name": "Department for Business and Trade"},
    "enablingActs": [{"id": "MzWJdKz7", "name": "Trade Union and Labour Relations (Consolidation) Act 1992"}],
    "link": "https://www.legislation.gov.uk/ukdsi/2026/9780348285321",
}
ITEMS = [
    {"steps": ["Instrument created"], "itemDate": "2026-07-06T00:00:00", "sequence": 0, "houses": [],
     "link": "https://www.legislation.gov.uk/ukdsi/2026/9780348285321"},
    {"steps": ["Laid before the House of Commons"], "itemDate": "2026-07-06T00:00:00", "sequence": 2,
     "houses": ["Commons"], "link": "https://commonsbusiness.parliament.uk/Document/105371/Html"},
    {"steps": ["Motion to approve the instrument tabled by the Government"], "itemDate": "2026-09-15T00:00:00",
     "sequence": 5, "houses": ["Lords"], "link": None},
    {"steps": ["Debate in the House of Commons"], "itemDate": "2026-10-14T00:00:00", "sequence": 8,
     "houses": ["Commons"], "link": "https://hansard.parliament.uk/commons/2026-10-14/debates/X/Trade"},
    {"steps": ["Question put", "Division deferred"], "itemDate": "2026-10-14T00:00:00", "sequence": 9,
     "houses": ["Commons"], "link": None},
    {"steps": ["Approved by the House of Lords"], "itemDate": "2026-10-16T00:00:00", "sequence": 10,
     "houses": ["Lords"], "link": None},
    {"steps": ["Instrument made"], "itemDate": "2026-10-20T00:00:00", "sequence": 11, "houses": [],
     "link": "https://www.legislation.gov.uk/uksi/2026/1101/made"},
]


def parliament(calls: list[str], *, fail_open: bool = False, fail_detail: str | None = None,
               bad_list: bool = False) -> httpx.Client:
    rows = [listed("YS6GWjKx", NAME), listed("OLDer123", "Trade Unions (Old) Regulations 2025", "2025-01-10"),
            listed("NoLaid99", "Some Order 2026", None, paperMadeDate="2026-03-01T00:00:00", paperNumber=77)]

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        path = request.url.path.removeprefix(urlparse(API).path)
        q = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if path == "/StatutoryInstrument":
            if bad_list:
                return httpx.Response(200, json={"something": "else"})
            if q.get("ParliamentaryProcessConcluded") == "false":
                if fail_open:
                    return httpx.Response(503)
                return httpx.Response(200, json={"items": [{"value": rows[0]}], "totalResults": 1})
            skip, take = int(q["Skip"]), int(q["Take"])
            return httpx.Response(200, json={"items": [{"value": v} for v in rows[skip:skip + take]],
                                             "totalResults": len(rows)})
        iid = path.split("/")[2]
        if iid == fail_detail:
            return httpx.Response(500)
        if path.endswith("/BusinessItems"):
            return httpx.Response(200, json=ITEMS if iid == "YS6GWjKx" else [])
        value = DETAIL if iid == "YS6GWjKx" else next(r for r in rows if r["id"] == iid)
        return httpx.Response(200, json={"value": value})

    return httpx.Client(transport=httpx.MockTransport(answer))


NOW = datetime(2026, 12, 8, 6, 0, tzinfo=UTC)


def test_the_update_reads_the_list_then_details_one_request_a_second(tmp_path):
    store, calls, pauses = StatutoryStore(tmp_path / STORE_FILE), [], []
    out = sync(store, client=parliament(calls), per_run=2, now=NOW, sleep=pauses.append)
    assert out["listed"] == 3 and out["fetched"] == 2 and out["instruments"] == 3 and out["with_details"] == 2
    assert len(pauses) == len(calls) and set(pauses) == {1.0}  # a pause after every request
    details = [c for c in calls if "/StatutoryInstrument/" in c]
    assert len(details) == 4  # two instruments, two requests each, the newest laid first
    assert "YS6GWjKx" in details[0]
    assert store.get("YS6GWjKx")["concluded"] == 0 and store.get("OLDer123")["concluded"] == 1
    # the next update fetches the one left, and nothing whose procedure has concluded
    calls.clear()
    sync(store, client=parliament(calls), per_run=10, now=NOW, sleep=lambda s: None)
    assert [c for c in calls if c.endswith("/BusinessItems")] == [f"{API}/StatutoryInstrument/NoLaid99/BusinessItems"]
    # a day later, only the one still before Parliament is read again
    calls.clear()
    sync(store, client=parliament(calls), per_run=10, now=datetime(2026, 12, 9, 6, 0, tzinfo=UTC),
         sleep=lambda s: None)
    assert [c for c in calls if c.endswith("/BusinessItems")] == [f"{API}/StatutoryInstrument/YS6GWjKx/BusinessItems"]


def test_a_failure_keeps_the_last_good_copy(tmp_path):
    store = StatutoryStore(tmp_path / STORE_FILE)
    sync(store, client=parliament([]), per_run=10, now=NOW, sleep=lambda s: None)
    before = store.get("YS6GWjKx")
    # the list of those still open could not be read: which have concluded is left as it was
    sync(store, client=parliament([], fail_open=True), per_run=0, now=NOW, sleep=lambda s: None)
    assert store.get("OLDer123")["concluded"] == 1 and store.get("YS6GWjKx")["concluded"] == 0
    # an instrument's details could not be read: counted, and the rest carry on
    out = sync(store, client=parliament([], fail_detail="YS6GWjKx"), per_run=10,
               now=datetime(2026, 12, 10, tzinfo=UTC), sleep=lambda s: None)
    assert out["failed"] == 1 and store.get("YS6GWjKx")["detail"] == before["detail"]
    # a list in a shape this code does not know: an error, and nothing changed
    with pytest.raises(ValueError):
        sync(store, client=parliament([], bad_list=True), now=NOW, sleep=lambda s: None)
    assert store.counts() == {"instruments": 3, "with_details": 3}
    assert store.get("../etc") is None and store.names(["'; drop", "YS6GWjKx"]) == {"YS6GWjKx": NAME}


def test_names_compare_without_draft_or_punctuation():
    assert core("Draft Trade Unions (Right to Access Workplaces) Regulations 2026") == core(NAME)
    assert same_subject(NAME, "Trade Unions (Right to Access Workplaces) Regulations 2026")
    assert not same_subject(NAME, "Trade Unions")  # a short heading is not enough on its own
    assert not same_subject(NAME, None)


def test_a_deferred_division_is_found_by_the_question_put_not_its_heading():
    """Commons deferred divisions are headed with the Act an instrument is made under ("Trade Unions"), and two
    instruments under one heading are told apart by what was said before each division."""
    day = date(2026, 10, 14)
    rid = "uk.org.publicwhip/debate/2026-10-14c.{}"
    divisions = [
        (rid.format("400.1"), "commons", day, 81, "Deferred Divisions", "Trade Unions", 330, 110),
        (rid.format("404.1"), "commons", day, 82, "Deferred Divisions", "Trade Unions", 326, 115),
        (rid.format("410.1"), "commons", day, 83, "Something Else", None, 300, 200),
    ]
    records = [
        (rid.format("399.1"), day, "debates", "Deferred Divisions", "Trade Unions",
         "That the draft Code of Practice on Industrial Action Ballots, which was laid before this House on 6 July, "
         "be approved."),
        (rid.format("403.2"), day, "debates", "Deferred Divisions", "Trade Unions",
         "That the draft Trade Unions (Right to Access Workplaces) Regulations 2026, which were laid before this "
         "House on 6 July, be approved."),
        (rid.format("409.1"), day, "debates", "Something Else", None, "I beg to move the motion."),
    ]
    found = {c["number"]: c for c in contexts(divisions, records)}
    assert core(NAME) in found[82]["context"]
    assert core(NAME) not in found[81]["context"] and core(NAME) not in found[83]["context"]
    assert "codeofpracticeonindustrialactionballots" in found[81]["context"]


@pytest.fixture()
def site(indexed_settings, tmp_path, monkeypatch):
    path = indexed_settings.data_dir / STORE_FILE
    path.unlink(missing_ok=True)
    store = StatutoryStore(path)
    sync(store, client=parliament([]), per_run=10, now=NOW, sleep=lambda s: None)
    # the fixtures hold no division on an instrument: one division of theirs stands in for it
    division = {"house": "commons", "day": date(2025, 12, 16), "number": 393, "major": "Deferred Divisions",
                "minor": "Trade Unions", "ayes": 118, "noes": 340, "context": core(f"That the draft {NAME} be approved")}
    monkeypatch.setattr(StatutoryInstruments, "_division_index", lambda self: [division])
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False, pages=True)
    yield TestClient(app), store
    path.unlink(missing_ok=True)


def test_the_page_shows_dates_steps_divisions_and_links_and_leaves_out_decisions_without_a_vote(site):
    client, store = site
    with store.connect() as con:  # laid in time for the stand-in division
        con.execute("UPDATE instruments SET commons_laid = '2025-12-01', lords_laid = NULL, laid = '2025-12-01' "
                    "WHERE id = 'YS6GWjKx'")
    i = client.get("/api/statutory-instruments/YS6GWjKx").json()
    assert i["si_number"] == "SI 2026/1101" and i["made"] == "2026-10-20"  # from the made instrument's address
    assert i["laid_by"] == "Department for Business and Trade" and i["in_force"] == "2026-10-30"
    assert i["acts"] == ["Trade Union and Labour Relations (Consolidation) Act 1992"]
    steps = [s for x in i["steps"] for s in x["steps"]]
    assert "Debate in the House of Commons" in steps and "Laid before the House of Commons" in steps
    for left_out in ("Question put", "Division deferred", "Approved by the House of Lords", "Instrument created"):
        assert left_out not in steps
    assert [d["number"] for d in i["divisions"]] == [393]
    assert i["divisions"][0]["path"].startswith("/divisions/commons/2025-12-16/393")
    assert i["preceded_by"]["name"] == "Trade Unions (Old) Regulations 2025"
    page = client.get(i["path"])
    assert page.status_code == 200
    text = page.text
    for expected in ("SI 2026/1101", "draft affirmative procedure", "Department for Business and Trade",
                     "https://www.legislation.gov.uk/ukdsi/2026/9780348285321", i["divisions"][0]["path"],
                     "Decisions taken without a vote", "Open Parliament Licence",
                     "/statutory-instruments/OLDer123/"):
        assert expected in text, expected
    assert "Approved by the House of Lords" not in text and "Question put" not in text


def test_addresses_lists_and_the_sitemap(site):
    client, _ = site
    short = client.get("/statutory-instruments/YS6GWjKx", follow_redirects=False)
    assert short.status_code == 301 and short.headers["location"].startswith("/statutory-instruments/YS6GWjKx/trade")
    wrong = client.get("/statutory-instruments/YS6GWjKx/some-other-name", follow_redirects=False)
    assert wrong.status_code == 301
    assert client.get("/statutory-instruments/Nothing1").status_code == 404
    assert client.get("/statutory-instruments/bad..id").status_code == 404
    assert client.get("/api/statutory-instruments/Nothing1").status_code == 404
    assert client.get("/statutory").status_code == 404  # the frame alone
    index = client.get("/statutory-instruments")
    assert index.status_code == 200 and NAME in index.text and "/statutory-instruments/year/2026" in index.text
    year = client.get("/statutory-instruments/year/2025")
    assert year.status_code == 200 and "Trade Unions (Old) Regulations 2025" in year.text and NAME not in year.text
    assert client.get("/statutory-instruments/year/1066").status_code == 404
    # an instrument never laid is listed by the year it was made
    assert "Some Order 2026" in client.get("/statutory-instruments/year/2026").text
    sitemap = client.get("/sitemap-statutory-instruments.xml").text
    assert "/statutory-instruments/YS6GWjKx/trade-unions" in sitemap and "/statutory-instruments/year/2025" in sitemap
    assert "sitemap-statutory-instruments.xml" in client.get("/sitemap.xml").text
