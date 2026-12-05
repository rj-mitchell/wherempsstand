"""A restore from a backup does not bring back what was erased after the backup was made (hansard/erased.py; the
charity's privacy plan of December 2026, Part C, item 8; docs/DECISIONS.md, 66).

The scenario is the one the plan names: a backup is made; then a report is closed (its contact address deleted), a
statement is withdrawn by its author, another statement's confirming address is deleted, and a briefing is withdrawn;
then the backup is restored. Without the record of erasures every one of them would be back."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from typer.testing import CliRunner

from hansard import cli, erased
from hansard.store.wts import BACKUPS

from . import test_observe  # noqa: F401  (its fixture, ``site``)
from .test_observe import ask, site  # noqa: F401

STATEMENT = {"name": "Ada Example", "role": "MP for Somewhere", "text": "My position is set out in the record I gave.",
             "link": None}


def run(*args, exit_code=0):
    result = CliRunner().invoke(cli.app, list(args))
    assert result.exit_code == exit_code, result.output
    return result.output


def rows(site, sql, *args):  # noqa: F811
    con = sqlite3.connect(site.state.path)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def test_a_restore_does_not_bring_back_what_was_erased_since_the_backup(site, tmp_path):  # noqa: F811
    replies = site.app.state.replies
    bid = ask(site)[-1]["briefing_id"]
    item = f"/b/{bid}"
    assert site.post("/api/report", {"kind": "correction", "contact": "reader@example.org",
                                     "message": "The date in the second point is wrong."})[0] == 200
    assert site.post("/api/report", {"kind": "general", "contact": "other@example.org",
                                     "message": "A report that stays open throughout."})[0] == 200
    withdrawn = replies.submit(item=item, email="ada@member.example", visitor=None, **STATEMENT)
    shown = replies.submit(item=item, email="bea@member.example", visitor=None, **{**STATEMENT, "name": "Bea Example"})
    for sid in (withdrawn, shown):
        replies.publish(sid, checked="Replied from the published address")

    # the nightly backup, as the timer makes it
    backups = tmp_path / "backups"
    assert "where-they-stand-" in run("backup", "--to", str(backups))
    (archive,) = backups.glob(f"{BACKUPS.prefix}*")

    # the next day: a report is closed, a statement withdrawn, a briefing withdrawn
    site.clock.advance(days=1)
    closed = next(r["id"] for r in replies.reports() if r["contact"] == "reader@example.org")
    replies.close(closed, outcome="resolved", note="Put right.")
    replies.withdraw(withdrawn, note="Its author asked.")
    assert site.app.state.parts.archive.withdraw(bid, "It named a private person.")
    before = {"contacts": rows(site, "SELECT id, contact FROM wts_reports ORDER BY id"),
              "statements": rows(site, "SELECT id, status FROM wts_statements ORDER BY id"),
              "briefing": rows(site, "SELECT withdrawn_at, withdrawn_reason FROM wts_briefings WHERE id = ?", bid)}
    assert before["contacts"][0]["contact"] is None and before["contacts"][1]["contact"] == "other@example.org"

    # the restore: the command notes what the live database had erased, then puts the backup in its place
    run("restore", str(archive), "--yes")
    back = rows(site, "SELECT id, contact FROM wts_reports ORDER BY id")
    assert back[0]["contact"] == "reader@example.org"                       # the backup holds it, as it must
    assert rows(site, "SELECT status FROM wts_statements WHERE id = ?", withdrawn) == [{"status": "published"}]
    assert rows(site, "SELECT withdrawn_at FROM wts_briefings WHERE id = ?", bid) == [{"withdrawn_at": None}]
    record = erased.read(site.state.path)
    assert {(e["what"], e["id"]) for e in record} == {("report-contact", closed), ("statement", withdrawn),
                                                      ("briefing", bid)}
    assert "example.org" not in erased.record_path(site.state.path).read_text()  # numbers and times, no address
    assert oct(erased.record_path(site.state.path).stat().st_mode & 0o777) == "0o600"

    # erased again, by the command the restore notes name (the site does the same when it starts, and each night)
    said = run("reapply-erased")
    assert said == ("Erased again after a restore: 1 report contact address(es) deleted, 1 statement(s) ended, "
                    "1 briefing(s) withdrawn.\n")
    assert rows(site, "SELECT id, contact FROM wts_reports ORDER BY id") == before["contacts"]
    assert rows(site, "SELECT id, status FROM wts_statements ORDER BY id") == before["statements"]
    assert rows(site, "SELECT withdrawn_at, withdrawn_reason FROM wts_briefings WHERE id = ?", bid) == before["briefing"]
    assert rows(site, "SELECT action, note FROM wts_statement_log WHERE statement = ? ORDER BY id DESC LIMIT 1",
                withdrawn) == [{"action": "withdrawn",
                                "note": "Ended again after a restore from a backup made before it ended."}]
    # the statement still shown, and the report still open, are as they were: nothing else is touched
    assert rows(site, "SELECT email FROM wts_statements WHERE id = ?", shown) == [{"email": "bea@member.example"}]
    assert run("reapply-erased") == "Nothing erased had come back: no restore to make good.\n"


def test_the_site_erases_again_when_it_starts_and_the_nightly_tidy_says_what_it_did(site, tmp_path):  # noqa: F811
    from fastapi.testclient import TestClient

    from hansard.api.app import create_app

    replies = site.app.state.replies
    assert site.post("/api/report", {"kind": "correction", "contact": "reader@example.org",
                                     "message": "The date in the second point is wrong."})[0] == 200
    backups = tmp_path / "backups"
    run("backup", "--to", str(backups))
    (archive,) = backups.glob(f"{BACKUPS.prefix}*")
    site.clock.advance(days=1)
    (report,) = replies.reports()
    replies.close(report["id"], outcome="resolved")
    assert "1 new erasure(s) noted in erased.jsonl." in run("tidy")       # the night's tidy notes it
    run("restore", str(archive), "--yes")
    assert rows(site, "SELECT contact FROM wts_reports") == [{"contact": "reader@example.org"}]
    # the site is started again on the restored database, as the restore notes say: before it answers anything
    TestClient(create_app(site.settings, pipeline=site.pipeline, state=site.state, clock=site.clock))
    assert rows(site, "SELECT contact FROM wts_reports") == [{"contact": None}]
    assert "Nothing erased had come back: no restore to make good. 0 new erasure(s) noted" in run("tidy")


def test_a_number_alone_is_never_enough_and_old_entries_go(tmp_path):
    """After a restore the next report takes the number of one that came after the backup: an entry is matched by
    its number and its time of arrival together. An entry no backup could still contradict is dropped."""
    db = tmp_path / "state.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE wts_reports (id INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT, page TEXT, message "
                "TEXT NOT NULL, contact TEXT, briefing_id TEXT, status TEXT, closed_at TEXT, resolution TEXT, "
                "public_note TEXT)")
    now = datetime(2026, 12, 5, 12, tzinfo=UTC)
    con.execute("INSERT INTO wts_reports (id, at, message, contact, closed_at) VALUES (1, ?, 'x', NULL, ?)",
                ((now - timedelta(days=3)).isoformat(), (now - timedelta(days=1)).isoformat()))
    con.commit()
    assert erased.note(db, now) == 1 and erased.note(db, now) == 0
    # a different report now has the number 1 (the database was restored, and a new report arrived)
    con.execute("UPDATE wts_reports SET at = ?, contact = 'new@example.org', closed_at = NULL WHERE id = 1",
                (now.isoformat(),))
    con.commit()
    assert erased.reapply(db, now) == {"report-contact": 0, "statement": 0, "briefing": 0}
    assert con.execute("SELECT contact FROM wts_reports").fetchone() == ("new@example.org",)
    con.close()
    later = now + timedelta(days=erased.KEEP_DAYS + erased.THREE_MONTHS + 5)
    assert json.loads(erased.record_path(db).read_text().splitlines()[0])["id"] == 1
    erased.note(db, later)
    assert erased.read(db) == []                     # too old for any backup still kept to hold the address
    assert BACKUPS.keep_offsite < erased.KEEP_DAYS   # an erasure is remembered longer than any backup lasts
    with pytest.raises(FileNotFoundError):
        erased.record_path(tmp_path / "nowhere" / "state.sqlite").read_text()
    assert erased.note(tmp_path / "nowhere" / "state.sqlite", now) == 0
