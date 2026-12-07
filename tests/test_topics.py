"""Topic briefings (refreshed only when due and when the evidence has changed) and featured briefings."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from wts_core.adapters.hashing import HashingEmbedder

from hansard.api.app import create_app
from hansard.api.usage import desk
from hansard.config import REPO_ROOT
from hansard.engine import Engine
from hansard.rag.pipeline import Pipeline
from hansard.rag.query_parse import ParsedQuery
from hansard.store.state import StateDB
from hansard.topics import is_due, load_topics, refresh_topics, versions

from .conftest import model_of
from .test_rag import TODAY, FakeClient

TOKEN = {"Authorization": "Bearer s3cret-token"}

TOPICS = """
[[topic]]
slug = "trial-by-jury"
title = "Trial by jury"
area = "Justice"
question = "trial by jury"
description = "Jury trials and the courts."
"""


class ReadingClient(FakeClient):
    """Like FakeClient, but reads the question successfully (the topic words become the search text)."""

    def _parse(self, **kw):
        text = kw["messages"][0]["content"].removeprefix("Question: ")
        return NS(stop_reason="end_turn", usage=None, parsed_output=ParsedQuery(
            search_text=text, date_from=None, date_to=None, houses=[], regions=[], parties=[], speakers=[],
            offices=[], genders=[], age_bands=[], tenure=[], majority_bands=[], group_by="role", portfolios=[],
            wants_votes=False, interpretation="All records."))


@pytest.fixture()
def site(indexed_settings, tmp_path, monkeypatch):
    monkeypatch.setenv("HANSARD_ADMIN_TOKEN", "s3cret-token")
    topics = tmp_path / "topics.toml"
    topics.write_text(TOPICS)
    s = dataclasses.replace(indexed_settings, raw={**indexed_settings.raw,
                                                   "topics": {"file": str(topics), "max_per_run": 4}})
    pipe = Pipeline(s, Engine(s, embedder=HashingEmbedder(64), today=TODAY), client=model_of(ReadingClient()),
                    today=TODAY)
    state = StateDB(tmp_path / "state.sqlite")
    client = TestClient(create_app(s, pipe, state))
    return s, pipe, state, client


def refresh(site, settings=None, pipeline=None, **kw):
    """The update's refresh of the topics, on the site's own spending record, caps and saved briefings."""
    s, pipe, state, client = site
    settings = settings or s
    parts = client.app.state.parts if settings is s else desk(settings, client.app.state.core)
    return refresh_topics(settings, state, pipeline or pipe, parts, progress=lambda m: None, **kw)


def standing(site, slug="trial-by-jury"):
    return versions(site[2], site[3].app.state.parts.archive, slug)


def test_the_real_topic_list_is_valid_and_neutral():
    topics = load_topics(REPO_ROOT / "config" / "topics.toml")
    assert len(topics) >= 10
    for t in topics:
        q = t.question.lower()
        assert "?" in t.question and not q.startswith(("why", "should", "isn't", "is it right")), t.slug
        assert "past twelve months" in q, t.slug


def test_topic_is_written_then_not_rewritten_until_due_and_changed(site):
    s, pipe, state, client = site
    res = refresh(site)
    assert res[0]["outcome"].startswith("rewritten")
    first = standing(site)[0]["briefing_id"]

    # straight away: not due
    assert refresh(site)[0]["outcome"].startswith("written 0 days ago")

    # a week on, with new records: due, but the evidence is the same, so not rewritten (no cost)
    week_ago = (datetime.now(UTC) - timedelta(days=8)).isoformat(timespec="seconds")
    with state.connect() as con:
        con.execute("UPDATE topic_versions SET records_up_to = '2000-01-01', prepared_at = ?", (week_ago,))
    out = refresh(site)[0]["outcome"]
    assert out.startswith("evidence unchanged") and len(standing(site)) == 1
    topic = load_topics(s.config_path.parent / s.raw["topics"]["file"])[0]
    assert is_due(topic, state, client.app.state.parts.archive, "2026-10-01")[1] == "checked recently: evidence unchanged"
    assert is_due(topic, state, client.app.state.parts.archive, "2026-10-01", datetime.now(UTC) + timedelta(days=1))[0]  # checked again next day

    # forced: a second version; the first stays at its address
    assert refresh(site, force=True)[0]["outcome"].startswith("rewritten")
    vs = standing(site)
    assert len(vs) == 2 and vs[1]["briefing_id"] == first

    detail = client.get("/api/topics/trial-by-jury").json()
    assert detail["briefing"]["id"] == vs[0]["briefing_id"] and len(detail["versions"]) == 2
    page = client.get("/topics/trial-by-jury")
    assert page.status_code == 200 and "Trial by jury: where MPs and peers stand" in page.text
    assert 'name="robots"' not in page.text  # topic pages are for search engines to find
    # the topic's own share card: its title, never a reader's question, and its current briefing's checks
    assert '<meta property="og:image" content="http://testserver/topics/trial-by-jury/card.png" />' in page.text
    assert '<meta property="og:image:alt" content="Where MPs Stand: Trial by jury. Briefing written by AI' in page.text
    card = client.get("/topics/trial-by-jury/card.png")
    assert card.status_code == 200 and card.headers["content-type"] == "image/png"
    folder = s.data_dir / "cards"
    assert [p.name for p in folder.glob("topic-*")] == [f"topic-trial-by-jury-{vs[0]['briefing_id']}.v3.png"]
    stale = folder / f"topic-trial-by-jury-{vs[1]['briefing_id']}.v3.png"
    stale.write_bytes(b"the card of last week's briefing")
    assert client.get("/topics/trial-by-jury/card.png").content == card.content and not stale.exists()
    assert client.get("/topics/no-such-topic/card.png").status_code == 404
    assert client.get("/topics/no-such-topic").status_code == 404
    listing = client.get("/api/topics").json()
    assert listing["topics"][0]["current"]["briefing_id"] == vs[0]["briefing_id"]
    assert "/topics/trial-by-jury" in client.get("/sitemap-briefings.xml").text


def test_topics_stop_at_the_budget_and_without_a_key(site):
    s, pipe, state, _ = site
    broke = dataclasses.replace(s, raw={**s.raw, "usage": {**s.raw["usage"], "daily_spend_cap_usd": 0}})
    assert refresh(site, settings=broke)[0]["outcome"].startswith("skipped:")
    keyless = Pipeline(s, pipe.engine, client=None, today=TODAY)
    keyless.has_model = lambda: False
    assert refresh(site, pipeline=keyless)[0]["outcome"] == "skipped: no API key"
    assert standing(site) == []


def test_featuring_a_briefing(site):
    s, pipe, state, client = site
    refresh(site)
    bid = standing(site)[0]["briefing_id"]
    assert 'name="robots" content="noindex"' in client.get(f"/b/{bid}").text  # not featured: hidden from search
    assert client.post("/api/admin/featured", json={"briefing": f"https://wherempsstand.com/b/{bid}"}).status_code == 403
    r = client.post("/api/admin/featured", json={"briefing": f"https://wherempsstand.com/b/{bid}",
                                                  "title": "Juries"}, headers=TOKEN)
    assert r.status_code == 200
    assert client.post("/api/admin/featured", json={"briefing": "bbbbbbbbbb"}, headers=TOKEN).status_code == 404
    featured = client.get("/api/topics").json()["featured"]
    assert featured[0]["id"] == bid and featured[0]["title"] == "Juries" and featured[0]["blurb"]
    page = client.get(f"/b/{bid}").text
    assert 'name="robots"' not in page
    assert "<title>Juries | Where MPs Stand</title>" in page  # the owner's own title for a featured briefing
    assert f"/b/{bid}" in client.get("/sitemap-briefings.xml").text
    assert client.delete(f"/api/admin/featured/{bid}", headers=TOKEN).status_code == 200
    assert client.get("/api/topics").json()["featured"] == []


def test_a_new_version_with_unsourced_names_or_tallies_is_held_back(site, monkeypatch):
    """A topic page goes live with no review: a new version whose text with no source names a person or gives a
    vote's tally is not published, and the previous version stays (the owner, 7 December 2026, answer 1)."""
    import hansard.topics as topics
    from hansard.topics import held_back

    seg = lambda text, status="unsupported": {"text": text, "status": status}  # noqa: E731
    cards = [{"type": "sources", "sources": [{"speaker": {"name": "Jo Smith"}},
                                             {"rebels": [{"name": "Sam Patel"}]}]}]
    for text in ("Councillor P. Maginnis opposed it.", "Jo Smith opposed it.", "Sam Patel voted against.",
                 "The motion fell by 30 votes to 12.", "It passed, 214 for and 120 against.",
                 "Members voted 30 to 12.", "Lord Smith of Finsbury spoke."):
        assert held_back({"segments": [seg(text)]}, cards), text
    for text in ("Several members opposed it.", "It was debated for 3 hours in 2024.", "Jo Smith opposed it."):
        status = "cited" if text.startswith("Jo") else "unsupported"
        assert held_back({"segments": [seg(text, status)]}, cards) is None, text
    assert held_back({"segments": [seg("A first point by Mr Jones", "invalid")]}, [])

    assert refresh(site)[0]["outcome"].startswith("rewritten")
    first = standing(site)[0]["briefing_id"]
    monkeypatch.setattr(topics, "held_back", lambda answer, events: "a sentence with no source names a person")
    out = refresh(site, force=True)[0]["outcome"]
    assert out == "held back: a sentence with no source names a person; kept the previous version"
    assert [v["briefing_id"] for v in standing(site)] == [first]
    # it was paid for: tried again a refresh period later, not at the next update
    s, _, state, client = site
    topic = load_topics(s.config_path.parent / s.raw["topics"]["file"])[0]
    week_ago = (datetime.now(UTC) - timedelta(days=8)).isoformat(timespec="seconds")
    with state.connect() as con:
        con.execute("UPDATE topic_versions SET records_up_to = '2000-01-01', prepared_at = ?", (week_ago,))
    archive = client.app.state.parts.archive
    assert is_due(topic, state, archive, "2026-10-01") == (False, "held back recently: tried again a week after")
    assert is_due(topic, state, archive, "2026-10-01", datetime.now(UTC) + timedelta(days=8))[0]
