"""A checked briefing on each sitting MP's page: what they have raised in Parliament since the general election.

Written once, by hand, with ``hansard summaries write`` (docs/DECISIONS.md, decision 51), and kept: each says when it
was prepared and how far the record went, like any saved briefing, and is written again only when the owner says so.

The briefing is the site's own, never a reader's: a fixed question in the site's words, and a fixed reading of it
(no model reads the question), so nothing in it can be steered by how a question was put. Its evidence is chosen
from the record without AI: the subjects the MP raised on the most separate days since the election, and in the last
twelve months (``People.topics``), each searched on its own in their contributions only, so that no one subject fills
the sources. What leads is what they raised most, by the site's own count and not the model's impression of the
sources, and the briefing is asked to start with what matters most in it; it is not balanced across subjects for the
sake of it (the owner, 29 November 2026: "don't sacrifice importance for neutrality"). It is written through the same
pipeline and the same checks as a reader's briefing, never weaker, and kept like one, at ``/b/<id>``, where a member
named in it can ask for a correction or reply.

Every one is about a named person and nobody asked for it, so, like a topic page (``topics.held_back``), it is not
kept if what it says with no source could mislead (``fault``): it is written once more, told what was wrong, and if
that fails too the MP has none until the next run (docs/DECISIONS.md, decision 100).

What a run spends is counted towards neither of the site's caps, as a test run's is not, so a run cannot pause
readers' briefings: the run has its own limit (``--max-cost``), says what it spent, and each summary keeps its cost.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import zip_longest
from typing import Any

from wts_core.usage import SavedBriefings

from hansard.api.briefings import keep, summary_text
from hansard.config import Settings
from hansard.rag.pipeline import AskRequest, Pipeline
from hansard.store.state import StateDB, utcnow

log = logging.getLogger(__name__)

SINCE = date(2024, 7, 4)  # the general election: every sitting MP's present term began on or after it
ELECTION = "the general election on 4 July 2024"
MIN_SUBJECTS = 3  # fewer subjects than this on the record since the election: no summary, rather than a thin one
SUBJECTS = 8  # the subjects searched, most raised first
RECENT = timedelta(days=365)  # the subjects of this long count beside those since the election: a minister since moved
#                               to a committee's chair was summed up by their old department's answers alone
MAX_UNSOURCED = 2  # passages with no source, the closing note aside, before a summary is written again
ATTEMPTS = 2
FAILURES = 3  # one after another: the run stops, as the same cause would fail every other one too
KIND = "member_summary"  # the saved briefing's mode, so the page and the admin can tell it from a reader's


def question_for(name: str) -> str:
    """The summary's question, in the site's words: the same for every MP but their name."""
    return (f"What has {name} raised in Parliament since {ELECTION}? Start with what matters most in their "
            "record.")


@dataclass
class Member:
    person_id: str
    name: str
    number: int


def counted(people: Any, person_id: str, since: date = SINCE) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The subjects the MP raised on the most separate days, most first, with the days (from the record, no AI): since
    ``since``, and in the last twelve months."""
    today = people.today or date.today()
    return tuple(people.topics(person_id, limit=SUBJECTS, since=start, min_days=1)["topics"]
                 for start in (since, max(since, today - RECENT)))


def subjects(people: Any, person_id: str, since: date = SINCE) -> list[str]:
    """The subjects searched: those raised most since ``since`` and those raised most in the last twelve months, in
    turn, each once."""
    return in_turn(*counted(people, person_id, since))


def in_turn(overall: list[dict[str, Any]], recent: list[dict[str, Any]]) -> list[str]:
    both = (t["subject"] for pair in zip_longest(overall, recent) for t in pair if t)
    return list(dict.fromkeys(both))[:SUBJECTS]


NOTE = (
    "This summary goes on {name}'s own page with nobody having asked for it, so it must be fair to their whole record.\n"
    "- The site counted the subjects they raised on the most separate days, most first. Since the election: {overall}. "
    "In the last twelve months: {recent}. Let this count, not the number of search results, decide what comes first "
    "and what has most space. The search results are a selection: never say from them that a subject is the member's "
    "main, largest, most frequent or most persistent one, or that their record is mostly or almost entirely about "
    "something. Do not give the count itself, or say that subjects were counted.\n"
    "- Where the result titles show that their role changed (a minister who later chairs a committee or sits on the "
    "backbenches), say what they raised in each role, the most recent first, in the opening points as well as in what "
    "follows. This comes before the count: never open with a role they no longer hold.\n"
    "- Every sentence outside the \"About the evidence:\" paragraph carries a citation on all its words, its opening "
    "words included. Write each sentence once: never write one without a citation and then the same point or "
    "quotation again with one. If a point cannot be cited, leave it out.")
AGAIN = ("An earlier version was not used, because {why}. The passages were:\n{passages}\nWrite the summary afresh from "
         "the search results, citing each such point where you make it, or leaving it out.")


def note_for(name: str, overall: list[dict[str, Any]], recent: list[dict[str, Any]]) -> str:
    """What the summary is asked besides its question: the site's own count, and what it must not do."""
    def listed(found: list[dict[str, Any]]) -> str:
        return "; ".join(f"{t['subject']} ({t['days']} day{'s' if t['days'] != 1 else ''})" for t in found) or "none"
    return NOTE.format(name=name, overall=listed(overall), recent=listed(recent))


# markup the model wrote into the text itself: its own citation tags, whose citations are then lost, or HTML
_MARKUP = re.compile(r"</?[a-z][^<>\n]*>|\bcite index\b", re.I)
# two capitalised words together, not at the start of a sentence: a person's name, or a body's or a place's. The sources
# and honorifics a topic page's rule goes by miss someone who is neither a member nor given a title.
_NAME = re.compile(r"(?<=[a-z,;:(] )[A-Z][\w'’-]+ [A-Z][\w'’-]+")
_QUOTED = re.compile(r"[\"“]([^\"“”]+)[\"”]")


def _repeated(markdown: str) -> list[str]:
    """Each line that gives the same quotation twice: a sentence written without its source, then again with it."""
    out = []
    for line in markdown.splitlines():
        quoted = [" ".join(re.findall(r"[\w'’]+", q.lower())) for q in _QUOTED.findall(line)]
        quoted = [q for q in quoted if len(q.split()) >= 3]
        if any(a in b or b in a for i, a in enumerate(quoted) for b in quoted[i + 1:]):
            out.append(line.strip())
    return out


def fault(answer: dict[str, Any], events: list[dict[str, Any]], name: str) -> tuple[str, list[str]] | None:
    """Why a summary is not kept, and the passages at fault, or None: markup left in the text, a passage with no
    source that names a person or gives a vote's tally (as a topic page's rule) or that may name one (two capitalised
    words together: wider than it need be, as writing a summary again costs little), a quotation given twice in one
    line, or more than a couple of passages with no source. The closing note on the evidence needs none."""
    from hansard.topics import held_back

    marked = [line.strip() for line in (answer.get("markdown") or "").splitlines() if _MARKUP.search(line)]
    if marked:
        return "markup is left in the text", marked
    bare = [s for s in answer.get("segments") or [] if s.get("status") in ("unsupported", "invalid")
            and "about the evidence" not in (s.get("text") or "").lower()]
    texts = [" ".join((s.get("text") or "").split()) for s in bare]
    surname = re.compile(rf"(?<![\w-]){re.escape(name.split()[-1])}(?![\w-])")
    named = [t for t in texts if surname.search(t)]
    if named:
        return "a sentence with no source names the member", named
    why = held_back({"segments": bare}, events)
    if why:
        return why, texts
    perhaps = [t for t in texts if _NAME.search(t)]
    if perhaps:
        return "a sentence with no source may name a person", perhaps
    twice = _repeated(answer.get("markdown") or "")
    if twice:
        return "a quotation is given twice", twice
    if len(texts) > MAX_UNSOURCED:
        return f"{len(texts)} passages have no source", texts
    return None


def plan_for(m: Member, found: list[str], since: date = SINCE) -> dict[str, Any]:
    """The fixed reading of the summary's question: their own Commons contributions since the election, on the
    subjects they raised most. Handed to the pipeline as a reader's edited plan is, so no model reads it."""
    return {
        "search_text": "; ".join(found),
        "filters": {"date_from": since.isoformat(), "houses": ["commons"], "person_ids": [m.person_id]},
        "speakers": [{"person_id": m.person_id, "name": m.name}],
        "interpretation": (f"{m.name}'s own contributions in the Commons since {ELECTION}, on the subjects they "
                           f"raised on the most separate days, since then and in the last year: "
                           f"{', '.join(found[:5])}."),
        "parser": "fixed",
    }


# the record of summaries


def current(state: StateDB, archive: SavedBriefings, person_id: str) -> dict[str, Any] | None:
    """The MP's newest summary still standing (a withdrawn briefing is passed over), or None."""
    with state.connect() as con:
        rows = con.execute("SELECT briefing_id, prepared_at, records_up_to, cost_usd FROM member_summaries "
                           "WHERE person_id = ? ORDER BY prepared_at DESC, rowid DESC", (person_id,)).fetchall()
    for r in rows:
        b = archive.get(r["briefing_id"])
        if b is not None and b.withdrawn_at is None:
            return dict(r)
    return None


def for_page(state: StateDB, archive: SavedBriefings, person_id: str) -> dict[str, Any] | None:
    """What the member's page shows: the summary's opening, its address and when it was prepared."""
    from hansard.api.briefings import get_briefing

    cur = current(state, archive, person_id)
    if cur is None:
        return None
    b = get_briefing(archive, cur["briefing_id"])
    final = next((e for e in (b or {}).get("events", []) if e.get("type") == "final"), {})
    text = summary_text(final.get("answer"), limit=600)
    if not text:
        return None
    return {"briefing_id": cur["briefing_id"], "path": f"/b/{cur['briefing_id']}", "text": text,
            "prepared_at": cur["prepared_at"], "records_up_to": cur["records_up_to"]}


# writing


def sitting_mps(people: Any) -> list[Member]:
    """Every sitting MP, by name."""
    return [Member(people.resolve(p["number"]), p["name"], p["number"])
            for p in people.search(current_only=True, limit=5000)
            if p.get("house") == "commons" and p.get("number")]


def _written(pipeline: Pipeline, req: AskRequest) -> tuple[list[dict[str, Any]], dict[str, Any] | None, str | None]:
    """One attempt: the events to keep, the final one, and what went wrong, if anything."""
    kept: list[dict[str, Any]] = []
    final: dict[str, Any] | None = None
    error = None
    try:
        for ev in pipeline.run(req):
            if ev["type"] == "text":
                continue
            kept.append(ev)
            if ev["type"] == "final":
                final = ev
            elif ev["type"] == "error":
                error = ev.get("message")
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return kept, final, error


def write_summaries(settings: Settings, state: StateDB, pipeline: Pipeline, people: Any, archive: SavedBriefings,
                    *, max_cost_usd: float, only: list[int] | None = None, sample: int | None = None,
                    force: bool = False, since: date = SINCE,
                    progress: Callable[[str], None] = log.info) -> dict[str, Any]:
    """Write a summary for each sitting MP who has none (or every one, with ``force``), stopping before the run's
    spending would pass ``max_cost_usd``. ``only`` limits it to these members' numbers; ``sample`` to the first so
    many (to measure the price before a full run). Returns what happened, member by member, and what was spent."""
    from hansard.evaluate import cost_usd

    members = sitting_mps(people)
    if only:
        members = [m for m in members if m.number in set(only)]
    if sample is not None:
        members = members[:sample]
    spent, results, written, costs, failures = 0.0, [], 0, [], 0

    def note(m: Member, outcome: str, cost: float = 0.0) -> None:
        results.append({"number": m.number, "name": m.name, "outcome": outcome, "cost_usd": round(cost, 4)})
        progress(f"  {m.name} ({m.number}): {outcome}" + (f", ${cost:.3f}" if cost else ""))

    for m in members:
        if not force and current(state, archive, m.person_id) is not None:
            note(m, "already written")
            continue
        # stop before a summary that could pass the limit: one costs no more than the dearest so far, plus half
        dearest = max(costs, default=0.15)
        if spent + dearest * 1.5 > max_cost_usd:
            note(m, "not written: the run's limit is reached")
            break
        if not pipeline.has_model():
            note(m, "skipped: no API key")
            break
        overall, recent = counted(people, m.person_id, since)
        found = in_turn(overall, recent)
        if len(found) < MIN_SUBJECTS:
            note(m, f"not written: {len(found)} subject(s) on the record since the election, too few for a summary")
            continue
        q, asked = question_for(m.name), note_for(m.name, overall, recent)
        cost, wrong, error = 0.0, None, None
        for attempt in range(ATTEMPTS):
            again = ""
            if attempt and wrong:
                again = "\n\n" + AGAIN.format(why=wrong[0], passages="\n".join(f"- {t[:300]}" for t in wrong[1][:8]))
            req = AskRequest(question=q, mode="summary", plan=plan_for(m, found, since), subjects=found,
                             note=asked + again)
            kept, final, error = _written(pipeline, req)
            cost += cost_usd((final or {}).get("usage"), settings, (final or {}).get("model"))
            answer = (final or {}).get("answer")
            if error or not answer or answer.get("no_records"):
                break
            wrong = fault(answer, kept, m.name)
            if wrong is None:
                break
        spent += cost
        if cost:
            costs.append(cost)
        if error or not answer:
            note(m, f"failed: {error or 'no briefing was written'}", cost)
            failures += 1
            if failures >= FAILURES:
                break
            continue
        failures = 0
        if answer.get("no_records"):
            note(m, "not written: no records found", cost)
            continue
        if wrong:
            note(m, f"held back: {wrong[0]}", cost)
            continue
        meta = keep(archive, state, q, {"mode": "summary", "kind": KIND, "person_id": m.person_id}, kept, final)
        with state.connect() as con:
            con.execute("INSERT INTO member_summaries (person_id, briefing_id, prepared_at, records_up_to, cost_usd, "
                        "written_at) VALUES (?, ?, ?, ?, ?, ?)", (m.person_id, meta["briefing_id"],
                                                                  meta["prepared_at"], meta["records_up_to"], cost,
                                                                  utcnow()))
        written += 1
        note(m, f"written ({meta['briefing_id']})", cost)
    return {"members": len(members), "written": written, "spent_usd": round(spent, 4),
            "mean_usd": round(sum(costs) / len(costs), 4) if costs else None, "results": results}
