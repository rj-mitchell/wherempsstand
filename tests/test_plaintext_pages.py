import re
from pathlib import Path

from hansard.api.plaintext import (
    committee_text,
    devolved_day_text,
    edm_text,
    group_text,
    inquiry_text,
    with_text,
)


def test_committee_and_inquiry_text():
    c = {"name": "Treasury Committee", "house": "Commons", "category": "Select", "start": "2000-01-01", "end": None,
         "url": "https://x", "purpose": "Scrutinises <the> Treasury.",
         "inquiries": [{"id": 7, "title": "Bank & money", "open": "2025-01-02", "close": None}],
         "top_organisations": [{"organisation": "Bank of England", "n": 4}]}
    html = committee_text(c)
    assert html.startswith("<h1>Treasury Committee</h1>") and "Scrutinises &lt;the&gt; Treasury." in html
    assert '<a href="/inquiries/7">Bank &amp; money</a> (2 January 2025)' in html and "Bank of England (4)" in html
    i = inquiry_text({"title": "Bank & money", "type": "Inquiry", "open": "2025-01-02", "close": "2025-06-01",
                      "url": None, "committees": [{"name": "Treasury Committee"}], "publications": [],
                      "sessions": [{"date": "2025-02-03", "witnesses": [{"name": "A Person", "organisation": "Org"}]}]})
    assert "<h1>Bank &amp; money</h1>" in i and "Inquiry by the Treasury Committee, 2 January 2025 to 1 June 2025" in i
    assert "3 February 2025: A Person, Org" in i
    # two sessions on one day are told apart by the time each began; a body's witness may have no name, and its
    # role and organisation are given, once each, with no comma before them (the UX audit of December 2026)
    i = inquiry_text({"title": "Football", "sessions": [
        {"date": "2026-11-18", "start": "09:30", "witnesses": [{"name": None, "role": "Chair",
                                                                "organisation": "Independent Football Regulator"}]},
        {"date": "2026-11-18", "start": "10:15", "witnesses": [{"name": "A Person", "role": "Director",
                                                                "organisation": "Independent Football Regulator"}]},
        {"date": "2026-11-25", "start": "14:00", "witnesses": []}]})
    assert "18 November 2026 at 09:30: Chair, Independent Football Regulator</li>" in i
    assert "18 November 2026 at 10:15: A Person, Director, Independent Football Regulator</li>" in i
    assert "<li>25 November 2026: witnesses not listed</li>" in i, "a session alone on its day has no time"


def test_group_devolved_and_motion_text():
    g = group_text({"title": "APPG on Cycling", "purpose": "Promote cycling.", "category": "Subject Group",
                    "categories": None, "secretariat": None, "source_url": "https://y",
                    "members": [{"name": "A MP", "role": "Chair"}],
                    "benefits": [{"funder": "Bikes Ltd", "type": "Benefits In Kind", "value": "1,500-3,000",
                                  "received": "2026-01-01"}]})
    assert "<h1>APPG on Cycling</h1>" in g and "<li>A MP (Chair)</li>" in g and "Bikes Ltd: Benefits In Kind, £1,500-3,000" in g
    d = devolved_day_text({"body": "Senedd", "date": "2026-10-14", "contributions": 1, "speakers": 1,
                           "official_url": None, "items": [{"kind": "heading", "text": "Questions"},
                                                           {"kind": "said", "speaker": {"name": "A MS", "party": "Plaid"},
                                                            "paragraphs": ["Diolch."]}]})
    assert d.startswith("<h1>Senedd, 14 October 2026</h1>") and "<h3>A MS (Plaid)</h3><p>Diolch.</p>" in d
    m = edm_text({"title": "T", "uin": "1", "date_tabled": "2026-01-01", "sponsors_count": 1})
    assert "Signed by 1 member." in m


def test_text_goes_into_the_page_root():
    page = '<body><div id="group-root"><p class="muted">Fetching the group page.</p></div></body>'
    assert with_text(page, "<h1>X</h1>") == '<body><div id="group-root"><h1>X</h1></div></body>'
    status = '<body><div id="group-root"><p class="muted" role="status">Fetching the group officers, members and benefits.</p></div></body>'
    assert with_text(status, "<h1>X</h1>") == '<body><div id="group-root"><h1>X</h1></div></body>'


def test_every_page_template_takes_its_text():
    """Each web/*.html with an app root still matches, so a change to its placeholder can't silently drop the text."""
    web = Path(__file__).resolve().parents[1] / "web"
    pages = [p for p in sorted(web.glob("*.html")) if re.search(r'<div id="[\w-]+-root">', p.read_text())]
    assert pages
    for p in pages:
        assert "<h1>X</h1>" in with_text(p.read_text(), "<h1>X</h1>"), p.name


def test_home_fallback_gives_way_to_a_pages_own_text():
    page = ('<body><!-- note -->\n<noscript class="home-fallback"><main>Asking needs JavaScript</main></noscript>\n'
            '<div id="root"></div></body>')
    out = with_text(page, "<h1>A briefing</h1>")
    assert "home-fallback" not in out and "note" not in out
    assert out == '<body><div id="root"><main class="wts-wrap thread prose"><h1>A briefing</h1></main></div></body>'
    assert with_text(page, None) == page  # no text of its own: the home page's stays


def test_index_lists_go_where_the_app_draws_its_list_and_pages_link_to_members():
    from hansard.api.plaintext import debate_text, week_text, with_heading, with_list

    page = ('<h1>Bills</h1><p class="intro-text wts-lede">Every bill.</p>'
            '<div id="bills-live" aria-live="polite"><p class="muted">Fetching the list of bills.</p></div>')
    out = with_list(page, '<ul><li><a href="/bills/x">X</a></li></ul>')
    assert '<div id="bills-live" aria-live="polite"><div class="server-list"><ul>' in out and "Fetching" not in out
    assert with_list(page, None) == page
    archive = with_heading(page, "Bills debated in 2024", "The 3 bills debated in 2024.")
    assert "<h1>Bills debated in 2024</h1>" in archive
    assert '<p class="intro-text wts-lede">The 3 bills debated in 2024.</p>' in archive  # still the kit's lede
    d = debate_text({"title": "Rail", "chamber_name": "House of Commons", "date": "2026-11-18",
                     "items": [{"kind": "said", "speaker": {"name": "Ann <MP>", "number": 1, "slug": "ann-mp"},
                                "paragraphs": ["Hello."]}]})
    assert '<h3><a href="/people/1/ann-mp">Ann &lt;MP&gt;</a></h3>' in d
    m = edm_text({"title": "T", "uin": "1", "date_tabled": "2026-01-01", "sponsors_count": 2,
                  "sponsor": {"name": "Ann", "number": 1, "slug": "ann"},
                  "sponsors": [{"name": "Bob", "number": 2, "slug": "bob", "party": "Labour"},
                               {"name": "Cy", "withdrawn": "2026-01-02"}]})
    assert 'by <a href="/people/1/ann">Ann</a>' in m and '<li><a href="/people/2/bob">Bob</a> (Labour)</li>' in m
    assert "Cy" not in m  # a withdrawn signature is not listed
    w = week_text({"start": "2026-11-16", "days": [], "previous": "2026-11-09", "next": None})
    assert '<a href="/weeks/2026-11-09">The week before</a>' in w and '<a href="/weeks">Every week</a>' in w
    assert "<h1>Week of 16 November 2026</h1>" in w  # the heading the app gives the page


def test_a_members_text_has_the_fixed_notes_and_a_tiny_majority():
    from hansard.api.plaintext import person_text

    core = {"name": "A Member", "status": "MP for Somewhere (Sinn Féin)",
            "notes": ["Sinn Féin MPs do not take their seats, so they make no speeches or votes in the Commons."],
            "seats": [{"constituency": "Somewhere", "results": [
                {"election": "2024 general election", "majority": 6, "pct": 0.0}]}]}
    text = person_text(core, None)
    assert "<p>Sinn Féin MPs do not take their seats" in text
    assert "majority 6 (under 0.1%)" in text


def test_a_members_text_gives_each_contribution_its_address_and_ministers_their_note():
    from hansard.api.plaintext import contribution_id, person_text

    assert contribution_id("uk.org.publicwhip/debate/2026-12-01c.848.2") == "c-debate-2026-12-01c-848-2"
    core = {"name": "A Member", "status": "MP for Somewhere", "offices": [
        {"kind": "gov", "title": "Minister of State", "start": "2024-07-08", "end": None}]}
    activity = {"contributions": [{"record_id": "uk.org.publicwhip/debate/2026-12-01c.848.2", "date": "2026-12-01",
                                   "chamber": "House of Commons", "excerpt": "Words.", "twfy_url": "https://t.example/"}],
                "voting": {"votes": 278, "rebellions": 6}}
    text = person_text(core, activity)
    assert '<li id="c-debate-2026-12-01c-848-2">' in text
    assert "278 votes recorded" in text
    assert "<p>Ministers vote with the government under collective responsibility.</p>" in text
    assert "collective responsibility" not in person_text({**core, "offices": []}, activity)
