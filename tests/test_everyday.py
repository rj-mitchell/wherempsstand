"""Everyday words read before a question is parsed (the research plan of 8 December 2026, M3; decision 91)."""

from __future__ import annotations

from hansard.rag import everyday
from hansard.rag.query_parse import parse_offline


def _plan(q: str):
    plan = parse_offline(q, {})
    everyday.apply(plan, q)
    return plan


def test_second_jobs_and_side_hustles_find_the_register_of_interests():
    for q in ("Which MPs have second jobs?", "MPs' side hustles", "outside earnings of Conservative MPs"):
        plan = _plan(q)
        assert "register of members' financial interests" in plan.search_text, q
        assert plan.see == [{"path": "/people", "text": everyday.table()[0].see_text}], q
        assert "Register of Members' Financial Interests" in everyday.hint(q)


def test_how_did_my_mp_vote_asks_for_votes_and_points_to_the_postcode_box():
    plan = _plan("How did my MP vote on the Rwanda bill?")
    assert plan.wants_votes and plan.see[0]["path"] == "/people#your-mp"
    assert _plan("How did my MP’s votes go on fracking?").see[0]["path"] == "/people#your-mp"
    assert _plan("Show me Diane Abbott's voting record").wants_votes


def test_ordinary_questions_are_untouched():
    for q in ("What have MPs said about the NHS?", "jobs in the steel industry", "the second reading",
              "Who has spoken about a bankroll?"):
        assert everyday.found(q) == [] and everyday.hint(q) == "", q
        plan = _plan(q)
        assert plan.see == [] and "see" not in plan.to_dict(), q


def test_a_model_reading_keeps_its_own_search_words_and_gets_the_pointers():
    plan = parse_offline("Which MPs have second jobs?", {})
    plan.parser, plan.search_text = "model", "MPs outside employment"
    everyday.apply(plan, plan.question)
    assert plan.search_text == "MPs outside employment" and plan.see


def test_every_entry_says_what_it_means_and_points_somewhere_real():
    from pathlib import Path

    web = Path(__file__).resolve().parents[1] / "web"
    for w in everyday.table():
        assert w.phrases and w.means and all(p == p.lower() for p in w.phrases)
        if w.see:
            assert w.see_text and (web / f"{w.see.lstrip('/').split('#')[0]}.html").is_file(), w.see
