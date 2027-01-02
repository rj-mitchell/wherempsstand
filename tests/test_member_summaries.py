"""Each sitting MP's summary (decision 51): written by hand through the full pipeline from a fixed question and a
fixed reading of it, kept as a saved briefing, shown on the member's page, and paid for outside the site's caps."""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient
from wts_core.adapters.hashing import HashingEmbedder

from hansard import member_summaries as ms
from hansard.api.app import create_app
from hansard.api.plaintext import person_text
from hansard.engine import Engine
from hansard.people import People
from hansard.rag.pipeline import Pipeline
from hansard.store.state import StateDB

from .conftest import model_of
from .test_rag import TODAY, FakeClient

JARVIS = 25067  # a sitting MP with two subjects in the fixtures' record since the election


@pytest.fixture()
def site(indexed_settings, tmp_path, monkeypatch):
    monkeypatch.setenv("HANSARD_ADMIN_TOKEN", "s3cret-token")
    indexed_settings = dataclasses.replace(indexed_settings, raw={**indexed_settings.raw, "summaries": {"shown": True}})
    fake = FakeClient()
    pipe = Pipeline(indexed_settings, Engine(indexed_settings, embedder=HashingEmbedder(64), today=TODAY),
                    client=model_of(fake), today=TODAY)
    state = StateDB(tmp_path / "state.sqlite")
    client = TestClient(create_app(indexed_settings, pipe, state))
    people = People(indexed_settings, pipe.engine.resolver, TODAY)
    return indexed_settings, pipe, state, client, people, fake


def write(site, **kw):
    s, pipe, state, client, people, _ = site
    kw.setdefault("max_cost_usd", 5.0)
    return ms.write_summaries(s, state, pipe, people, client.app.state.parts.archive, progress=lambda m: None, **kw)


def test_a_summary_is_the_mps_own_record_since_the_election_read_by_no_model(site, monkeypatch):
    s, pipe, state, client, people, fake = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    out = write(site, only=[JARVIS])
    assert out["written"] == 1 and out["results"][0]["outcome"].startswith("written")
    assert all("tools" not in c and "output_format" not in c for c in fake.calls)  # no model read the question
    cur = ms.current(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067")
    from hansard.api.briefings import get_briefing

    saved = get_briefing(client.app.state.parts.archive, cur["briefing_id"])
    assert saved["question"] == ("What has Dan Jarvis raised in Parliament since the general election on 4 July 2024? "
                                 "Start with what matters most in their record.")
    plan = next(e for e in saved["events"] if e["type"] == "plan")["plan"]
    assert plan["filters"]["person_ids"] == ["uk.org.publicwhip/person/25067"]
    assert plan["filters"]["date_from"] == "2024-07-04" and plan["filters"]["houses"] == ["commons"]
    assert plan["parser"] == "fixed" and "Poisons Act 1972" in plan["search_text"]
    sources = next(e for e in saved["events"] if e["type"] == "sources")["sources"]
    speakers = {(x.get("speaker") or {}).get("person_id") for x in sources if x.get("speaker")}
    assert speakers == {"uk.org.publicwhip/person/25067"}  # their own words only
    assert all(x["date"] >= "2024-07-04" for x in sources if x.get("date"))

    # a second run leaves it; --force writes a new one, and the newest is shown
    assert write(site, only=[JARVIS])["results"][0]["outcome"] == "already written"
    assert write(site, only=[JARVIS], force=True)["written"] == 1
    assert ms.current(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067")["briefing_id"] != \
        cur["briefing_id"]


def test_the_members_page_shows_it_and_a_withdrawn_one_goes(site, monkeypatch):
    s, pipe, state, client, people, _ = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    other = client.get("/api/people/26361?part=core").json()  # a sitting MP with no summary
    assert other["summary"] is None and person_text(other, None) == person_text({**other, "summary": None}, None)
    assert "Since the 2024 election" not in person_text(other, None)
    write(site, only=[JARVIS])
    core = client.get(f"/api/people/{JARVIS}?part=core").json()
    summary = core["summary"]
    assert summary["path"] == f"/b/{summary['briefing_id']}" and summary["text"]
    # the page's copy for readers without scripts and for search engines (the built page puts it in its root)
    page = person_text(core, None)
    assert "<h2>Since the 2024 election</h2>" in page
    assert "A summary written by AI from Dan Jarvis’s own words in Hansard, with every citation checked." in page
    assert f'href="/b/{summary["briefing_id"]}"' in page and "Prepared on " in page

    client.app.state.parts.archive.withdraw(summary["briefing_id"], "a test")
    assert ms.for_page(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067") is None


def test_a_run_stops_at_its_own_limit_and_never_counts_towards_the_caps(site, monkeypatch):
    s, pipe, state, client, people, _ = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    out = write(site, only=[JARVIS], max_cost_usd=0.1)
    assert out["written"] == 0 and out["results"][0]["outcome"] == "not written: the run's limit is reached"
    spending = client.app.state.parts.spending
    before = spending.spent_since("2000")
    write(site, only=[JARVIS])
    assert spending.spent_since("2000") == before  # the run's spending is its own: readers' caps are untouched


def test_no_summary_from_too_thin_a_record(site):
    out = write(site, only=[JARVIS])  # two subjects since the election, fewer than MIN_SUBJECTS
    assert out["written"] == 0 and "too few for a summary" in out["results"][0]["outcome"]


def test_subjects_leave_out_what_the_member_chaired_and_name_a_committees_bill(site):
    people = site[4]
    murrison = people.resolve(11132)  # chaired the Westminster Hall debate on residential buildings
    assert ms.subjects(people, murrison) == []
    pinkerton = people.resolve(26593)  # spoke in it: the subject without the chair's note
    assert ms.subjects(people, pinkerton) == ["Residential Buildings: Safety Remediation"]
    turley = people.resolve(25313)  # a Public Bill Committee's evidence session: the bill, not the heading
    assert ms.subjects(people, turley) == ["Immigration and Asylum Bill"]


def test_only_sitting_mps_and_the_question_in_the_sites_words():
    assert ms.question_for("A Member").startswith("What has A Member raised in Parliament since the general")
    assert ms.SINCE.isoformat() == "2024-07-04"


def test_the_command_writes_with_24_sources_at_low_effort_unless_told(monkeypatch, tmp_path):
    """What `hansard summaries write` hands the run: its own settings, never the site's as they stand."""
    from typer.testing import CliRunner

    from hansard import cli

    seen = {}

    def fake_write(settings, *args, **kw):
        seen["answer"] = dict(settings.answer)
        seen["max_cost"] = kw["max_cost_usd"]
        return {"members": 0, "written": 0, "spent_usd": 0.0, "mean_usd": None, "results": []}

    class Nothing:
        def __init__(self, *a, **k):
            self.engine = type("E", (), {"resolver": None})()
            self.today = None

    monkeypatch.setenv("HANSARD_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("hansard.member_summaries.write_summaries", fake_write)
    monkeypatch.setattr("hansard.rag.pipeline.Pipeline", Nothing)
    monkeypatch.setattr("hansard.people.People", Nothing)
    out = CliRunner().invoke(cli.app, ["summaries", "write", "--max-cost", "2"])
    assert out.exit_code == 0, out.output
    assert seen["answer"]["summary_effort"] == "low" and seen["answer"]["summary_sources"] == 24
    assert seen["max_cost"] == 2.0
    out = CliRunner().invoke(cli.app, ["summaries", "write", "--max-cost", "2", "--effort", "medium", "--sources", "16"])
    assert out.exit_code == 0 and seen["answer"]["summary_effort"] == "medium" and seen["answer"]["summary_sources"] == 16
    assert CliRunner().invoke(cli.app, ["summaries", "write", "--max-cost", "2", "--effort", "max"]).exit_code != 0


def test_the_pages_show_no_summary_until_the_owner_says_so(indexed_settings, tmp_path, monkeypatch):
    """Written and kept, but off the members' pages until [summaries] shown (off as it ships)."""
    assert indexed_settings.section("summaries").get("shown") is False
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    fake = FakeClient()
    pipe = Pipeline(indexed_settings, Engine(indexed_settings, embedder=HashingEmbedder(64), today=TODAY),
                    client=model_of(fake), today=TODAY)
    state = StateDB(tmp_path / "state.sqlite")
    client = TestClient(create_app(indexed_settings, pipe, state))
    people = People(indexed_settings, pipe.engine.resolver, TODAY)
    out = ms.write_summaries(indexed_settings, state, pipe, people, client.app.state.parts.archive, max_cost_usd=5.0,
                             only=[JARVIS], progress=lambda m: None)
    assert out["written"] == 1
    assert client.get(f"/api/people/{JARVIS}?part=core").json()["summary"] is None


def test_a_question_about_named_members_is_not_held_to_two_sources_each():
    """The cap on one speaker's sources keeps a briefing on a subject balanced; a question about named members shares
    the places between them (30 November 2026: questions about one member had 2 sources)."""
    from hansard.engine import per_speaker_cap

    assert per_speaker_cap(2, 24, []) == 2
    assert per_speaker_cap(2, 24, ["a"]) == 24
    assert per_speaker_cap(2, 24, ["a", "b"]) == 12
    assert per_speaker_cap(2, 16, ["a", "b", "c"]) == 6
    assert per_speaker_cap(5, 8, ["a", "b", "c", "d", "e"]) == 5  # never below the configured cap


def test_the_search_for_one_member_keeps_more_than_two_of_their_contributions(indexed_settings):
    from hansard.engine import Engine, Filters

    engine = Engine(indexed_settings, embedder=HashingEmbedder(64), today=TODAY)
    norris = "uk.org.publicwhip/person/25687"  # six contributions in the fixtures
    found = engine.search("trial by jury courts", Filters(person_ids=[norris]), limit=12, diversify=True)
    assert len(found.records) > 2
    assert {r["speaker"]["person_id"] for r in found.records if r.get("speaker")} == {norris}
    everyone = engine.search("trial by jury courts", Filters(), limit=12, diversify=True)
    per = {}
    for r in everyone.records:
        pid = (r.get("speaker") or {}).get("person_id")
        per[pid] = per.get(pid, 0) + 1
    assert max(per.values()) <= 2  # a subject's briefing is still balanced across speakers


def test_a_question_about_a_member_and_no_subject_searches_the_subjects_they_raised(indexed_settings):
    """The audit of December 2026: "What has Zarah Sultana been saying in Parliament?" had 2 sources, and so did
    "Iain Duncan Smith"; Stephen Flynn's had 3. Searched for the name, or for "speeches", the search found only the
    few records using those words. A question naming members and no subject now searches the subjects they raised
    on the most separate days, as each MP's summary does; one with a subject is searched as it was read."""
    from hansard.engine import Engine, Filters
    from hansard.rag.pipeline import QueryPlan, no_subject

    jardine = "uk.org.publicwhip/person/25675"  # four contributions in the fixtures, one of which names her
    pipe = Pipeline(indexed_settings, Engine(indexed_settings, embedder=HashingEmbedder(64), today=TODAY),
                    client=model_of(FakeClient()), today=TODAY)

    def plan(question: str, search_text: str) -> QueryPlan:
        p = QueryPlan(question, search_text, Filters(person_ids=[jardine]), interpretation="Christine Jardine.")
        p.speakers = [{"person_id": jardine, "name": "Christine Jardine", "query": "Christine Jardine"}]
        return p

    for q, text in [("What has Christine Jardine been saying in Parliament?", "Christine Jardine"),
                    ("Christine Jardine speeches", "Christine Jardine parliamentary speeches"),
                    ("what does Christine Jardine talk about in the Commons", "")]:
        assert no_subject(plan(q, text)), q
    for q, text in [("What has Christine Jardine said about asylum?", "asylum"),
                    ("What has Christine Jardine been saying?", "asylum and immigration")]:
        assert not no_subject(plan(q, text)), q

    by_name = plan("What has Christine Jardine been saying in Parliament?", "Christine Jardine")
    before = pipe.engine.search(by_name.search_text, by_name.filters, limit=24, diversify=True)
    pipe._their_subjects(by_name)
    assert by_name.search_text == "Immigration and Asylum Bill"
    assert by_name.interpretation.startswith("Christine Jardine. No subject was named")
    after = pipe.engine.search(by_name.search_text, by_name.filters, limit=24, diversify=True)
    assert (len(before.records), len(after.records)) == (1, 4)
    assert {r["speaker"]["person_id"] for r in after.records} == {jardine}


# decision 100: the sample of 1 January 2027


def seg(text, status="cited"):
    return {"text": text, "status": status}


def answer_of(*segments):
    return {"segments": list(segments), "markdown": "".join(s["text"] for s in segments)}


def test_a_summary_is_held_back_for_what_it_says_with_no_source():
    """The faults of the first ten, in their own shapes."""
    note = seg("About the evidence: the records are all Adam Jogee's own.", "unsupported")
    assert ms.fault(answer_of(seg('He said "roads are poor".'), note), [], "Adam Jogee") is None
    why, passages = ms.fault(answer_of(seg("- Jogee was critical of the council, as when he said ", "unsupported"),
                                       seg('"the failure to grit our roads"')), [], "Adam Jogee")
    assert why == "a sentence with no source names the member" and passages[0].startswith("- Jogee was critical")
    line = ('- He has pressed for support, as when he said energy costs are "pushing companies to the brink". He said '
            'energy costs are "pushing companies to the brink".')
    assert ms.fault(answer_of(seg(line)), [], "Adam Jogee")[0] == "a quotation is given twice"
    twice = '- He asked for "a fair funding deal".\n- On 3 June he again asked for "a fair funding deal".'
    assert ms.fault(answer_of(seg(twice)), [], "Adam Jogee") is None  # two points, each with its words
    clause = [seg(f", clause {n}", "unsupported") for n in range(4)]
    assert ms.fault(answer_of(*clause[:2]), [], "Adam Jogee") is None
    assert ms.fault(answer_of(*clause[:3]), [], "Adam Jogee")[0] == "3 passages have no source"
    assert ms.fault(answer_of(seg("It fell by 30 votes to 12", "unsupported")), [], "Adam Jogee")[0] == \
        "a sentence with no source gives a vote's tally"


def test_a_summary_is_held_back_for_markup_or_an_unsourced_name():
    """The faults found in reading the 629 summaries of 2 January 2027."""
    def answer_of(text: str, status: str = "supported") -> dict:
        return {"markdown": text, "segments": [{"text": text, "status": status}]}

    def why(text: str, status: str = "supported") -> str | None:
        found = ms.fault(answer_of(text, status), [], "Adam Jogee")
        return found[0] if found else None

    assert why('He raised (cite index="24-1">"the number of flights"</cite>.') == "markup is left in the text"
    assert why("**Housing: critical**<br>") == "markup is left in the text"
    assert why("Waits fell to < 18 weeks, and costs rose > 5%.") is None
    unsourced = " and asked for confirmation that Morgan McSweeney had held appropriate clearance."
    assert why(unsourced, "unsupported") == "a sentence with no source may name a person"
    assert why(unsourced) is None  # the same words with their source
    assert why(", in a Work and Pensions question answered in December 2026.", "unsupported") is None


def test_a_summary_at_fault_is_written_once_more_then_held_back(site, monkeypatch):
    s, pipe, state, client, people, fake = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    answers = iter([("it was at fault", ["- Jarvis said so"]), None])
    monkeypatch.setattr(ms, "fault", lambda *a: next(answers))
    out = write(site, only=[JARVIS])
    assert out["written"] == 1 and len(fake.calls) == 2
    first, second = (c["messages"][0]["content"][-1]["text"] for c in fake.calls)
    assert "An earlier version was not used" not in first
    assert "An earlier version was not used, because it was at fault" in second and "- Jarvis said so" in second
    once = out["spent_usd"] / 2

    monkeypatch.setattr(ms, "fault", lambda *a: ("it was at fault", ["x"]))
    before = ms.current(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067")
    out = write(site, only=[JARVIS], force=True)
    assert out["written"] == 0 and out["results"][0]["outcome"] == "held back: it was at fault"
    assert out["spent_usd"] == pytest.approx(once * 2, abs=1e-3)  # both attempts are paid for and counted
    assert ms.current(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067") == before


def test_the_note_gives_the_sites_own_count_and_each_subject_is_searched(site, monkeypatch):
    s, pipe, state, client, people, fake = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    searched = []
    real = pipe.engine.search
    monkeypatch.setattr(pipe.engine, "search", lambda text, *a, **k: searched.append(text) or real(text, *a, **k))
    write(site, only=[JARVIS])
    found = ms.subjects(people, "uk.org.publicwhip/person/25067")
    assert searched == found and len(found) == 2
    asked = fake.calls[0]["messages"][0]["content"][-1]["text"]
    assert f"Since the election: {found[0]} (1 day)" in asked and "In the last twelve months: " in asked
    assert "never open with a role they no longer hold" in asked  # the latest role comes before the count
    sources = [b for b in fake.calls[0]["messages"][0]["content"] if b["type"] == "search_result"]
    assert len({b["source"] for b in sources}) == len(sources)  # found under two subjects, sent once


def test_no_subject_fills_the_sources(site, monkeypatch):
    from types import SimpleNamespace as NS

    from hansard.engine import Filters
    from hansard.rag.pipeline import AskRequest, QueryPlan

    pipe = site[1]
    real = pipe.engine.search("poisons", limit=2)

    def search(text, *a, **k):
        own = [{"record_id": f"{text}{n}", "minor_heading": text if n % 2 else "Other", "date": "2026-01-01"}
               for n in range(20 if text == "A" else 2)]
        return dataclasses.replace(real, records=own, scored=[], candidates=len(own), no_records=False)

    monkeypatch.setattr(pipe.engine, "search", search)
    monkeypatch.setattr("hansard.rank.evidence.evidence_summary", lambda records, *a: NS(n=len(records)))
    res = pipe._subject_search(QueryPlan("q", "A; B; C", Filters()), AskRequest("q", subjects=["A", "B", "C"]), 9)
    ids = [r["record_id"] for r in res.records]
    assert len(ids) == 9 and {"B0", "B1", "C0", "C1"} <= set(ids)
    assert ids[:3] == ["A1", "B1", "C1"]  # what was said under the subject's own heading comes first


def test_recent_subjects_count_beside_those_since_the_election():
    """A minister who now chairs a committee was summed up by their old department's answers alone."""
    def days(*names):
        return [{"subject": n, "days": 3} for n in names]
    found = ms.in_turn(days(*[f"Old {n}" for n in range(8)]), days("Leasehold", "Old 0", "Fireworks"))
    assert found[:4] == ["Old 0", "Leasehold", "Old 1", "Old 2"] and "Fireworks" in found
    assert len(found) == ms.SUBJECTS == len(set(found))


def test_one_failure_does_not_end_a_long_run_but_three_in_a_row_do(site, monkeypatch):
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 0)
    tried = []

    def failing(pipeline, req):
        tried.append(req.question)
        return [], None, "the service is busy"

    monkeypatch.setattr(ms, "_written", failing)
    out = write(site)
    assert out["members"] > ms.FAILURES == len(tried) and out["written"] == 0


def test_a_summarys_own_page_says_the_question_is_the_sites(site, monkeypatch):
    s, pipe, state, client, people, _ = site
    monkeypatch.setattr(ms, "MIN_SUBJECTS", 1)
    write(site, only=[JARVIS])
    bid = ms.current(state, client.app.state.parts.archive, "uk.org.publicwhip/person/25067")["briefing_id"]
    from hansard.api.plaintext import briefing_text

    text = briefing_text(client.get(f"/api/briefings/{bid}").json())
    assert "Question set by this site, the same for every MP" in text and "asked by a reader" not in text


def test_subjects_that_tie_come_in_the_same_order_every_time(site):
    """Two subjects raised on as many days, last on the same one, came in whichever order the database gave them."""
    from hansard.people import People

    real = site[4].con

    class Ordered:
        """The record, its rows handed over in the order asked for."""
        def __init__(self, backwards):
            self.backwards = backwards

        def execute(self, sql, *a):
            out = real.execute(sql, *a)
            if "SELECT DISTINCT subject, date" not in sql:
                return out
            rows = sorted(out.fetchall(), reverse=self.backwards)
            return type("Rows", (), {"fetchall": lambda self: rows})()

    def found(backwards):
        people = People.__new__(People)
        people.__dict__.update(site[4].__dict__, con=Ordered(backwards))
        return ms.subjects(people, "uk.org.publicwhip/person/25067")

    assert len(found(False)) == 2 and found(True) == found(False)
