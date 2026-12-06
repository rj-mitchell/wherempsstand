"""What is live beside the home page's question box (the family kit's ``wts-live``, kit 2.8.0): the most discussed
debates of the latest week either House sat, from "In Parliament this week" (hansard/week.py), linked to their pages.

It is put into the home page as the server sends it (app.py), so it is there with scripts off and before they
arrive; the app keeps the same element when it starts (web/src/App.tsx). It holds facts with their dates and nothing
that moves. In a recess it says so, and names the dates of the last week Parliament sat (the owner, 5 December
2026), so last month's business is never shown as this week's."""

from __future__ import annotations

from datetime import date
from html import escape
from typing import Any

from hansard.api.briefings import fmt_date

PLACE = "<!--wts:live-->"
SHOWN = 3
COMMITTEES = "Public Bill Committees"  # the name hansard/week.py gives their sittings


def span(first: str, last: str) -> str:
    """Two days as a reader says them: "24 to 27 November 2026", "30 November to 3 December 2026"."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    if a == b:
        return fmt_date(last)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day} to {fmt_date(last)}"
    if a.year == b.year:
        return f"{a.day} {a.strftime('%B')} to {fmt_date(last)}"
    return f"{fmt_date(first)} to {fmt_date(last)}"


def pause_line(pause: dict[str, Any]) -> str:
    """The sentence for a pause in sittings: a recess, or a record that has not been updated."""
    if not pause.get("recess"):
        return f"There have been no sittings since {fmt_date(pause['last_sat'])}, and the record may not have been updated."
    commons, lords = pause.get("commons_last_sat"), pause.get("lords_last_sat")
    houses = (f"the Commons last sat on {fmt_date(commons)} and the Lords on {fmt_date(lords)}"
              if commons and lords and commons != lords else f"it last sat on {fmt_date(pause['last_sat'])}")
    return f"Parliament is in recess ({houses})."


def most_discussed(week: dict[str, Any]) -> list[dict[str, Any]]:
    """The week's debates with the most contributions, most first: question times are left out, being many
    subjects at once. Public Bill Committees' sittings come after the debates in the chambers and Westminster Hall,
    whatever their counts: a committee going through a bill line by line makes many short contributions, and is not
    what most people mean by the week's most discussed business. They are shown only to fill a quiet week."""
    found = [{**d, "date": day["date"], "chamber": ch["name"]}
             for day in week.get("days") or [] for ch in day.get("chambers") or [] for d in ch.get("debates") or []
             if d.get("path") and d.get("kind") != "Questions"]
    return sorted(found, key=lambda d: (d["chamber"] == COMMITTEES, -d["said"], d["date"], d["title"]))[:SHOWN]


def live_html(week: dict[str, Any] | None, pause: dict[str, Any] | None) -> str:
    """The element, or "" when the record has no week to show (a new install), so the question box has the row."""
    top = most_discussed(week) if week else []
    if not week or not top or not week.get("days"):
        return ""
    when = span(week["days"][0]["date"], week["days"][-1]["date"])
    e = escape
    parts = ['<aside class="wts-live home-live__strip" aria-labelledby="live-head">',
             f'<h2 class="wts-live__label" id="live-head">{"The last week Parliament sat" if pause else "In Parliament"}'
             f'<span class="wts-visually-hidden">: {e(when)}</span></h2>',
             f'<p class="wts-live__title" aria-hidden="true">{e(when)}</p>']
    if pause:
        parts.append(f'<p class="wts-live__meta home-live__pause">{e(pause_line(pause))}</p>')
    parts.append('<p class="wts-live__meta home-live__most">Most discussed</p><ul class="wts-live__list">' + "".join(
        f'<li><a href="{e(d["path"])}">{e(d["title"])}</a><span class="wts-live__meta">{d["said"]:,} contributions, '
        f'{e(d["chamber"])}, {e(fmt_date(d["date"]))}</span></li>' for d in top) + "</ul>")
    parts.append(f'<p class="wts-live__more"><a href="/this-week">{"That week" if pause else "The whole week"} in '
                 "Parliament</a></p></aside>")
    return "".join(parts)
