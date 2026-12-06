"""The home page's live element (hansard/api/live.py): the latest week's most discussed debates, beside the question
box, and the recess said plainly with the dates of the last week Parliament sat (the owner, 5 December 2026)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from hansard.api.live import live_html, pause_line, span

from .test_api import make_app

WEEK = {"start": "2026-11-23", "end": "2026-11-29", "days": [
    {"date": "2026-11-24", "chambers": [{"name": "House of Commons", "debates": [
        {"title": "Treasury", "kind": "Questions", "said": 90, "path": "/debates/a"},
        {"title": "Budget Resolutions", "kind": None, "said": 140, "path": "/debates/b"},
        {"title": "Fireworks Bill", "kind": None, "said": 12, "path": "/debates/c"}]}]},
    {"date": "2026-11-27", "chambers": [{"name": "House of Lords", "debates": [
        {"title": "Arts & Culture", "kind": None, "said": 30, "path": "/debates/d"},
        {"title": "No address", "kind": None, "said": 300, "path": None}]}]}]}
RECESS = {"last_sat": "2026-11-27", "commons_last_sat": "2026-11-24", "lords_last_sat": "2026-11-27",
          "record_to": "2026-12-03", "recess": True, "written_answers_since": 40, "written_statements_since": 2}


def test_dates_as_a_reader_says_them():
    assert span("2026-11-24", "2026-11-27") == "24 to 27 November 2026"
    assert span("2026-11-30", "2026-12-03") == "30 November to 3 December 2026"
    assert span("2026-12-29", "2027-01-02") == "29 December 2026 to 2 January 2027"
    assert span("2026-11-24", "2026-11-24") == "24 November 2026"


def test_the_most_discussed_debates_of_the_week():
    html = live_html(WEEK, None)
    assert html.startswith('<aside class="wts-live')
    assert ">In Parliament<" in html and "24 to 27 November 2026" in html
    # most contributions first; question time and debates with no page left out; titles escaped
    assert html.index("Budget Resolutions") < html.index("Arts &amp; Culture") < html.index("Fireworks Bill")
    assert "Treasury" not in html and "No address" not in html
    assert "140 contributions, House of Commons, 24 November 2026" in html
    assert '<a href="/this-week">The whole week in Parliament</a>' in html
    assert "recess" not in html


def test_a_recess_names_the_last_week_parliament_sat():
    html = live_html(WEEK, RECESS)
    assert "The last week Parliament sat" in html and "24 to 27 November 2026" in html
    assert pause_line(RECESS) == ("Parliament is in recess (the Commons last sat on 24 November 2026 and the Lords "
                                  "on 27 November 2026).")
    assert pause_line(RECESS) in html and "That week in Parliament" in html
    assert pause_line({**RECESS, "recess": False}).startswith("There have been no sittings since 27 November 2026")


def test_committee_sittings_come_after_the_chambers_debates():
    committee = {"name": "Public Bill Committees", "debates": [
        {"title": "Pension Schemes Bill", "kind": None, "said": 500, "path": "/debates/e"}]}
    busy = {**WEEK, "days": [{**WEEK["days"][0], "chambers": WEEK["days"][0]["chambers"] + [committee]},
                             WEEK["days"][1]]}
    html = live_html(busy, None)
    assert "Pension Schemes Bill" not in html  # three debates in the chambers fill the list
    quiet = {**WEEK, "days": [{"date": "2026-11-24", "chambers": [WEEK["days"][0]["chambers"][0], committee]}]}
    html = live_html(quiet, None)
    assert html.index("Budget Resolutions") < html.index("Fireworks Bill") < html.index("Pension Schemes Bill")


def test_nothing_to_show_leaves_the_question_box_the_row():
    assert live_html(None, None) == ""
    assert live_html({**WEEK, "days": []}, None) == ""


def test_the_home_page_has_it_as_it_is_sent(indexed_settings, tmp_path):
    # CI's Python job has no built app: the page sources stand in, the home page's as the build's home.html
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False, pages=True)
    (tmp_path / "dist" / "home.html").write_text((tmp_path / "dist" / "index.html").read_text(encoding="utf-8"),
                                                 encoding="utf-8")
    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200 and home.headers["content-type"].startswith("text/html")
    assert "<!--wts:live-->" not in home.text
    if 'class="home-live"' in home.text:  # the built page, with a record to show: in the drawing and the fallback
        assert home.text.count('<aside class="wts-live') == 2


def test_the_week_page_heads_a_recess_with_the_last_week_parliament_sat():
    from hansard.api.plaintext import week_text

    text = week_text(WEEK, RECESS)
    assert "<h1>The last week Parliament sat: 24 to 27 November 2026</h1>" in text
    assert '<p class="recess-note">Parliament is in recess (the Commons last sat on 24 November 2026' in text
    assert "<h1>Week of 23 November 2026</h1>" in week_text(WEEK)
