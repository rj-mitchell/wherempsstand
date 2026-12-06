"""What was written in a closed report is deleted six years after it is closed (src/hansard/old_reports.py; the
charity's retention schedule; docs/DECISIONS.md, 72)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from hansard import cli, old_reports

from .test_observe import site  # noqa: F401  (the fixture)


def rows(side, sql, *args):
    con = sqlite3.connect(side.state.path)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def test_a_closed_reports_words_go_after_six_years_and_what_the_corrections_log_shows_stays(site):  # noqa: F811
    replies = site.app.state.replies
    for message, contact in (("The date in the second point is wrong.", "reader@example.org"),
                             ("This one is closed without a public note.", None),
                             ("This one stays open however long it waits.", "open@example.org")):
        assert site.post("/api/report", {"kind": "correction", "message": message, "contact": contact,
                                         "page": "/people/10001"})[0] == 200
    listed, quiet, still_open = (r["id"] for r in reversed(replies.reports()))
    replies.close(listed, outcome="resolved", note="Checked against Hansard and put right.",
                  public_note="A date in one briefing was wrong; it was written again.")
    replies.close(quiet, outcome="dismissed", note="The briefing was right.")
    log_before = site.client.get("/api/corrections").json()

    def tidy():
        result = CliRunner().invoke(cli.app, ["tidy"])
        assert result.exit_code == 0, result.output
        return result.output

    site.clock.advance(days=6 * 365)                 # a day or two short of six years: nothing goes
    assert "Reports: 0 closed more than 6 years ago had what was written in them deleted." in tidy()
    assert rows(site, "SELECT message FROM wts_reports WHERE id = ?", listed) == [
        {"message": "The date in the second point is wrong."}]
    site.clock.advance(days=3)                       # six years and a day
    assert "Reports: 2 closed more than 6 years ago had what was written in them deleted." in tidy()
    kept = {r["id"]: r for r in rows(site, "SELECT * FROM wts_reports")}
    for rid in (listed, quiet):
        assert (kept[rid]["message"], kept[rid]["resolution"], kept[rid]["page"], kept[rid]["contact"]) == \
            ("", None, None, None)
        assert kept[rid]["kind"] == "correction" and kept[rid]["closed_at"] and kept[rid]["at"]
    assert kept[listed]["public_note"] == "A date in one briefing was wrong; it was written again."
    # the open report is as it was, apart from the contact a report nobody decided loses after three months
    assert kept[still_open]["message"] == "This one stays open however long it waits."
    assert kept[still_open]["page"] == "/people/10001"
    assert site.client.get("/api/corrections").json() == log_before  # the public log is made of what stays
    assert "Reports: 0 closed more than 6 years ago" in tidy()        # and it is done once


def test_the_notices_say_six_years_and_a_database_with_no_reports_is_left_alone(tmp_path):
    web = Path(__file__).parents[1] / "web"
    for notice in ("privacy.html", "privacy-measurement.html"):
        words = " ".join((web / notice).read_text().split())
        assert "What you wrote is deleted six years after the report is closed." in words, notice
        assert "what was written in a report six years after that" in words, notice
    assert old_reports.REPORT_YEARS == 6
    from datetime import UTC, datetime

    leap = datetime(2032, 2, 29, 12, tzinfo=UTC)
    assert old_reports._years_before(leap, 6) == "2026-02-28"
    assert old_reports.forget_old_reports(tmp_path / "nothing.sqlite", leap) == 0
    sqlite3.connect(tmp_path / "empty.sqlite").close()
    assert old_reports.forget_old_reports(tmp_path / "empty.sqlite", leap) == 0
