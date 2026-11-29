"""A checked briefing on each sitting MP's page: what they have raised in Parliament since the general election.

Written once, by hand, with ``hansard summaries write`` (docs/DECISIONS.md, decision 51), and kept: each says when it
was prepared and how far the record went, like any saved briefing, and is written again only when the owner says so.

The briefing is the site's own, never a reader's: a fixed question in the site's words, and a fixed reading of it
(no model reads the question), so nothing in it can be steered by how a question was put. Its evidence is chosen
from the record without AI: the subjects the MP raised on the most separate days since the election
(``People.topics``), searched in their own contributions only. What leads is what they raised most, and the briefing
is asked to start with what matters most in it; it is not balanced across subjects for the sake of it (the owner,
29 November 2026: "don't sacrifice importance for neutrality"). It is written through the same pipeline and the same
checks as a reader's briefing, never weaker, and kept like one, at ``/b/<id>``, where a member named in it can ask
for a correction or reply.

What a run spends is counted towards neither of the site's caps, as a test run's is not, so a run cannot pause
readers' briefings: the run has its own limit (``--max-cost``), says what it spent, and each summary keeps its cost.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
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


def subjects(people: Any, person_id: str, since: date = SINCE) -> list[str]:
    """The subjects the MP raised on the most separate days since ``since``, most first (from the record, no AI)."""
    found = people.topics(person_id, limit=SUBJECTS, since=since, min_days=1)
    return [t["subject"] for t in found["topics"]]


def plan_for(m: Member, found: list[str], since: date = SINCE) -> dict[str, Any]:
    """The fixed reading of the summary's question: their own Commons contributions since the election, on the
    subjects they raised most. Handed to the pipeline as a reader's edited plan is, so no model reads it."""
    return {
        "search_text": "; ".join(found),
        "filters": {"date_from": since.isoformat(), "houses": ["commons"], "person_ids": [m.person_id]},
        "speakers": [{"person_id": m.person_id, "name": m.name}],
        "interpretation": (f"{m.name}'s own contributions in the Commons since {ELECTION}, on the subjects they "
                           f"raised on the most separate days: {', '.join(found[:5])}."),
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
    spent, results, written, costs = 0.0, [], 0, []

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
        found = subjects(people, m.person_id, since)
        if len(found) < MIN_SUBJECTS:
            note(m, f"not written: {len(found)} subject(s) on the record since the election, too few for a summary")
            continue
        q = question_for(m.name)
        req = AskRequest(question=q, mode="summary", plan=plan_for(m, found, since))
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
        except Exception as exc:  # an API failure: stop, as the same cause would stop every other one too
            error = f"{type(exc).__name__}: {exc}"
        cost = cost_usd((final or {}).get("usage"), settings, (final or {}).get("model"))
        spent += cost
        answer = (final or {}).get("answer")
        if error or not answer:
            note(m, f"failed: {error or 'no briefing was written'}", cost)
            break
        if answer.get("no_records"):
            note(m, "not written: no records found", cost)
            continue
        meta = keep(archive, state, q, {"mode": "summary", "kind": KIND, "person_id": m.person_id}, kept, final)
        with state.connect() as con:
            con.execute("INSERT INTO member_summaries (person_id, briefing_id, prepared_at, records_up_to, cost_usd, "
                        "written_at) VALUES (?, ?, ?, ?, ?, ?)", (m.person_id, meta["briefing_id"],
                                                                  meta["prepared_at"], meta["records_up_to"], cost,
                                                                  utcnow()))
        costs.append(cost)
        written += 1
        note(m, f"written ({meta['briefing_id']})", cost)
    return {"members": len(members), "written": written, "spent_usd": round(spent, 4),
            "mean_usd": round(sum(costs) / len(costs), 4) if costs else None, "results": results}
