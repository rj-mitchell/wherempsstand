"""Everyday words for what the record calls something else ("second jobs" for outside interests), from
``config/everyday.toml`` (the research plan of 8 December 2026, M3; docs/DECISIONS.md, 91).

Read before a question is parsed. Each phrase found is told to the model that reads the question, which still reads
the question itself (the table does not replace it); with no model, the built-in rules apply it. A phrase found can
also point to the site's own page that answers it (each member's registered interests, the donations page), shown
under the reading of the question.
"""

from __future__ import annotations

import functools
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parents[3] / "config" / "everyday.toml"  # the repository's, for tests


def everyday_file(settings: Any) -> Path:
    """The table beside the site's settings file (config/everyday.toml)."""
    return Path(settings.config_path).parent / "everyday.toml"


@dataclass(frozen=True)
class Words:
    phrases: tuple[str, ...]
    means: str
    search: str = ""
    votes: bool = False
    see: str | None = None
    see_text: str | None = None

    def pattern(self) -> re.Pattern[str]:
        alts = "|".join(re.escape(p).replace(r"\ ", r"\s+") + r"(?:s|'s|’s)?" for p in self.phrases)
        return re.compile(rf"(?<![\w'’])(?:{alts})(?![\w])", re.I)


@functools.cache
def table(path: Path = FILE) -> tuple[Words, ...]:
    if not path.is_file():
        return ()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return tuple(Words(tuple(p.lower() for p in w["phrases"]), w["means"], w.get("search", ""),
                       bool(w.get("votes", False)), w.get("see"), w.get("see_text")) for w in raw.get("words", []))


def found(question: str, path: Path = FILE) -> list[tuple[str, Words]]:
    """(the words as the reader typed them, their entry) for each entry the question uses, in table order."""
    q = question.replace("’", "'")
    out = []
    for w in table(path):
        m = w.pattern().search(q)
        if m:
            out.append((question[m.start():m.end()], w))
    return out


def hint(question: str, path: Path = FILE) -> str:
    """What the model reading the question is told, or nothing when no everyday words are in it."""
    hits = found(question, path)
    if not hits:
        return ""
    return ("Everyday words in this question, and what they mean in the record (use them as a guide; the question "
            "is still yours to read):\n" + "\n".join(f'- "{said}": {w.means}' + (" (a question about votes)"
                                                                                   if w.votes else "")
                                                     for said, w in hits) + "\n\n")


def apply(plan: Any, question: str, path: Path = FILE) -> None:
    """The table's effect on a plan from the built-in rules (no model): words searched for and votes wanted. Every
    plan, from either reading, gets the pointers to the site's own pages."""
    for _, w in found(question, path):
        if plan.parser == "offline":
            if w.search and w.search not in plan.search_text:
                plan.search_text = f"{plan.search_text} {w.search}".strip()
            plan.wants_votes = plan.wants_votes or w.votes
    plan.see = pointers(question, path)


def pointers(question: str, path: Path = FILE) -> list[dict[str, str]]:
    seen: dict[str, dict[str, str]] = {}
    for _, w in found(question, path):
        if w.see and w.see_text and w.see not in seen:
            seen[w.see] = {"path": w.see, "text": w.see_text}
    return list(seen.values())
