"""Withdrawn briefings left off the public corrections log (config/corrections.toml; docs/DECISIONS.md, 59).

The owner asked on 4 December 2026 for the pre-launch test entry to come off the log: the briefing written as a test
during a pre-launch check and withdrawn on 18 November 2026. It is left off everywhere the log is shown (the
corrections page reads /api/corrections; the corrections feed), and is still withdrawn: its address says so.
"""

from __future__ import annotations

import pytest
from wts_core.testing import FixedClock
from wts_core.usage import BriefingArchive, BriefingListing

from hansard import cli
from hansard.api.briefings import new_briefing_id
from hansard.owner import replies_for
from hansard.replies import LeftOff, corrections, left_off_the_log, site_corrections
from hansard.store.wts import open_core

from .sides import scripted_side

TEST_ID = "hi4zxfp9hp"
TEST_NOTE = "Written as a test during a pre-launch check; not a reader's question."


@pytest.fixture
def site(tmp_path, monkeypatch):
    side = scripted_side(tmp_path, monkeypatch, requests_per_minute=1000)
    monkeypatch.setattr(cli, "CLOCK", side.clock)
    return side


def withdrawn(site, bid: str, note: str, on: str = "2026-11-18T10:15:00+00:00") -> None:
    """A briefing kept under ``bid`` and withdrawn with ``note`` at ``on``, in the site's own database."""
    clock = FixedClock(on)
    archive = BriefingArchive(open_core(site.settings, clock), new_id=new_briefing_id, clock=clock)
    assert archive.save("What has been said about trial by jury?", {}, [], id=bid).id == bid
    assert archive.withdraw(bid, note)


def test_the_list_names_the_pre_launch_test_briefing_with_its_reason():
    listed = left_off_the_log()
    assert [(e.briefing_id, e.withdrawn_on) for e in listed] == [(TEST_ID, "2026-11-18")]
    assert all(e.why for e in listed)


def test_the_pre_launch_test_is_off_the_log_the_page_and_the_feed_but_still_withdrawn(site):
    withdrawn(site, TEST_ID, TEST_NOTE)
    # withdrawn the same day with the same note, but not on the list: it stays on the log
    other = "abcdefghjk"
    withdrawn(site, other, TEST_NOTE, on="2026-11-18T11:00:00+00:00")

    log = site.get("/api/corrections")[1]["corrections"]
    assert [c["briefing_id"] for c in log] == [other]
    feed = site.client.get("/feeds/corrections.xml")
    assert feed.status_code == 200 and feed.text.count("<item>") == 1 and TEST_ID not in feed.text

    # its own address still says it was withdrawn
    page = site.client.get(f"/b/{TEST_ID}")
    assert page.status_code == 410 and "Briefing withdrawn" in page.text
    assert site.get(f"/api/briefings/{TEST_ID}") == [410, {"detail": "This briefing has been withdrawn."}]


def test_with_nothing_left_off_every_withdrawn_briefing_is_on_the_log(site):
    withdrawn(site, TEST_ID, TEST_NOTE)
    desk = replies_for(site.settings, site.clock)
    archive = BriefingArchive(open_core(site.settings, site.clock), new_id=new_briefing_id, clock=site.clock)
    assert [c["briefing_id"] for c in corrections(desk, archive, left_off=())] == [TEST_ID]
    assert corrections(desk, archive) == []


def listing(bid: str = TEST_ID, at: str | None = "2026-11-18T10:15:00+00:00", note: str | None = TEST_NOTE):
    return BriefingListing(bid, "2026-11-18T10:00:00+00:00", "A question.", at, note)


def test_an_entry_matches_only_on_every_key_it_gives():
    by_id = LeftOff(why="A test.", briefing_id=TEST_ID)
    assert by_id.matches(listing()) and not by_id.matches(listing("abcdefghjk"))
    assert not by_id.matches(listing(at=None))  # a briefing that is not withdrawn is never on the log anyway
    by_day_and_note = LeftOff(why="A test.", withdrawn_on="2026-11-18", withdrawn_note=TEST_NOTE)
    assert by_day_and_note.matches(listing("abcdefghjk"))
    assert by_day_and_note.matches(listing(note=TEST_NOTE.replace("'", "’") + " "))  # as typed or as shown
    assert not by_day_and_note.matches(listing(at="2026-11-19T10:15:00+00:00"))
    assert not by_day_and_note.matches(listing(note="It misquoted a minister."))


@pytest.mark.parametrize(("entry", "refused"), [
    ('why = "A test."', "by its id, or by both"),
    ('why = "A test."\nwithdrawn_on = 2026-11-18', "by its id, or by both"),
    ('briefing_id = "hi4zxfp9hp"', "say why"),
    ('briefing_id = "hi4zxfp9hp"\nwhy = "A test."\nnote = "x"', "unknown keys"),
    ('briefing_id = "hi4zxfp9hp"\nwhy = "A test."\nwithdrawn_on = "18 November"', "is a day"),
])
def test_an_entry_that_could_match_more_than_it_means_is_refused(tmp_path, entry, refused):
    path = tmp_path / "corrections.toml"
    path.write_text(f"[[left_off]]\n{entry}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=refused):
        left_off_the_log(path)


def test_without_the_file_nothing_is_left_off(tmp_path):
    assert left_off_the_log(tmp_path / "none.toml") == ()


@pytest.mark.site_corrections
def test_the_sites_own_corrections_are_on_the_log_newest_first(site, tmp_path):
    """Corrections the site made to its own pages (docs/DECISIONS.md, 79): each a day and a note, on the log with
    the reports' and withdrawals' entries, newest first; the free votes of the audit of 7 December 2026 among them."""
    own = site_corrections()
    assert own and all(c["kind"] == "correction" and c["briefing_id"] is None for c in own)
    assert any("Commons division 245" in c["note"] and c["date"] == "2026-12-07" for c in own)
    assert [c["date"] for c in own] == sorted((c["date"] for c in own), reverse=True)
    path = tmp_path / "corrections.toml"
    path.write_text('[[correction]]\ndate = 2026-12-07\n', encoding="utf-8")
    with pytest.raises(ValueError, match="date and a note"):
        site_corrections(path)
    # on the page's list and in the feed, with a withdrawn briefing, newest first
    withdrawn(site, "abcdefghjk", TEST_NOTE, on="2026-11-18T11:00:00+00:00")
    log = site.get("/api/corrections")[1]["corrections"]
    assert log == [*own, *(c for c in log if c["briefing_id"])] and log[-1]["briefing_id"] == "abcdefghjk"
    assert site.client.get("/feeds/corrections.xml").text.count("<item>") == len(own) + 1
