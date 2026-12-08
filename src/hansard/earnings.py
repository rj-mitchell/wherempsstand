"""Outside earnings in the last 12 months, from the Register of Members' Financial Interests as the UK Parliament
Members API gives it (``sources/earnings.py``; docs/DECISIONS.md, 95; the research plan of 8 December 2026, M5).

The definition, in the words the pages use (``DEFINITION``):

* Only the register's category 1, "Employment and earnings". Donations and other support (category 2), gifts,
  visits, property, shareholdings and the rest are not earnings and are not counted.
* The 12 months are the 12 whole calendar months before the month in which the register was read (read on
  8 December 2026: 1 December 2025 to 30 November 2026).
* A payment ("Payment: £…", with the date it was "Received on") counts in full if it was received in those months.
  A payment the register lists as expected ("Payment expected: …") has not been received and is not counted.
* An ongoing payment ("Remuneration: £… a month", "a year", "a quarter" or "a week") counts for each month it
  covers within those months: a year's amount is a twelfth a month, a quarter's a third, a week's 52 twelfths; a
  month it covers only in part counts in proportion to the days it covers. It covers the months from the date the
  register gives it as "From" (or, if it gives none, its role's "From", or else the date it was registered) to its
  "Until" (or its role's "Until", or else the end of the 12 months).
* Amounts are as the register states them, including payments the member says went to a company of theirs, to a
  charity or to their office budget. Hours are not used.
* Payments in kind are a separate figure beside the total, never added to it (decision 95, the owner's answer of
  8 December 2026): an entry with no sum of money at its start that describes what was given and states its
  "value £…" ("Payment: Return flights …, value £9,017.87"; "Remuneration: The use of a car …, value £14,000 a
  year"), as the register asks for a payment in kind. Its value, as the member stated it, is counted by the same
  rules of dates as a payment in money. It includes travel and accommodation paid for, goods bought, the use of a
  car or a property, and shares or share options at the value the member gave them.
* An entry this code cannot read (an amount that is not a sum in pounds, a payment with no date, a payment in kind
  with no value or more than one, shares with no value, an ongoing payment by the hour or the day, an ongoing
  payment or a payment in kind whose note says its sum was backdated, has changed, is for some other number of
  months or has not been paid yet, one that ends before it starts, or a line in another form) is not guessed: it
  is counted as unread and named on the member's page and on /interests, with the register's own words.

The total is rounded to the nearest pound only at the end. No AI.
"""

from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

from hansard.sources.earnings import FILE

DEFINITION = (
    "Payments received for employment and earnings outside Parliament (the register’s category 1) in the 12 whole "
    "calendar months before the month the register was read, as the member registered them. A one-off payment "
    "counts if it was received in those months; an ongoing payment (so much a month, a year, a quarter or a week) "
    "counts for the months it covered in them, a month covered in part in proportion to its days. Amounts are as "
    "registered, including payments a member says went to their own company, to a charity or to their office. "
    "Payments the register lists as expected but not yet received, donations and other support (category 2), "
    "gifts, visits, property and shareholdings are not counted, nor are payments in kind, which are a separate "
    "figure. Entries the site cannot read are not guessed: they are listed as not read."
)
IN_KIND = (
    "Payments in kind are shown separately and are not in the total: entries in the same category that describe "
    "what was given instead of a sum of money, such as travel and accommodation paid for, books bought, the use of "
    "a car or a property, or shares, with the value the member registered for it. The value is the member’s own "
    "figure, which may be an estimate or a valuation of shares. They are counted by the same rules of dates: a "
    "one-off payment if it was received in the 12 months, an ongoing one for the months it covered in them."
)
SOURCE = ("The Register of Members’ Financial Interests, as the UK Parliament Members API gives it, under the Open "
          "Parliament Licence v3.0.")

MONTHS = {m: i for i, m in enumerate(calendar.month_name) if m}
_DATE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\s+(\d{4})\b")
_AMOUNT = re.compile(r"^£\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?(?![\d,])")
# a payment in kind's stated value, as the register lays it out: "…, value £1,440" ("valued at" and "value as at" are
# not it)
_VALUE = re.compile(r"(?<![\w-])value (?=£)")
_PERIOD = re.compile(r"^\s*(?:a|an|per)\s+(month|year|annum|quarter|week)\b", re.I)
# an ongoing payment's note that says its sum is not simply so much for each period from "From" to "Until"
_CONFLICT = re.compile(r"\bbackdated\b|\b(?:increased|decreased|reduced|changed|rose|fell) from\b|"
                       r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven)[- ]months?\b|"
                       r"\byet to (?:start|begin|be paid)\b|\bnot yet (?:been )?(?:paid|received|started)\b", re.I)
PER_MONTH = {"month": Fraction(1), "year": Fraction(1, 12), "annum": Fraction(1, 12), "quarter": Fraction(1, 3),
             "week": Fraction(52, 12)}


def _date(text: str | None) -> date | None:
    m = _DATE.search(text or "")
    if not m:
        return None
    try:
        return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
    except ValueError:
        return None


def _field(text: str, name: str) -> str | None:
    """The text after ``name:`` up to the next ``|`` or line break, as the API lays an entry out ("From: 1 May
    2025. Until: 31 October 2025." holds both)."""
    m = re.search(r"\b" + re.escape(name) + r":\s*([^\r\n|]*)", text)
    return m.group(1).strip() if m else None


def _amount(text: str) -> tuple[Fraction, str] | None:
    """A sum in pounds at the start of ``text`` and what follows it."""
    m = _AMOUNT.match(text.strip())
    if not m:
        return None
    pounds = Fraction(m.group(1).replace(",", "")) + (Fraction(m.group(2)) if m.group(2) else 0)
    return pounds, text.strip()[m.end():]


def window(read_on: date) -> tuple[date, date]:
    """The 12 whole calendar months before the month ``read_on`` is in."""
    end = read_on.replace(day=1) - timedelta(days=1)
    start = date(end.year - 1, end.month, 1) + timedelta(days=calendar.monthrange(end.year - 1, end.month)[1])
    return start, end


def months_covered(start: date, until: date, w: tuple[date, date]) -> Fraction:
    """How many months of the window ``w`` the period ``start``..``until`` (both days included) covers, a month
    covered in part counting in proportion to its days."""
    lo, hi = max(start, w[0]), min(until, w[1])
    if lo > hi:
        return Fraction(0)
    total = Fraction(0)
    y, m = lo.year, lo.month
    while date(y, m, 1) <= hi:
        days = calendar.monthrange(y, m)[1]
        first, last = date(y, m, 1), date(y, m, days)
        covered = (min(hi, last) - max(lo, first)).days + 1
        total += Fraction(covered, days)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return total


def first_line(text: str) -> str:
    return " ".join((text or "").replace("\r", "\n").split("\n")[0].split())


def role(parent: str) -> str:
    """What the entry is for, as registered ("Role, work or services: …"), or its first line."""
    return _field(parent, "Role, work or services") or first_line(parent)


@dataclass
class Counted:
    entry: int | None
    role: str
    kind: str  # "payment" or "ongoing"
    amount: Fraction
    period: str | None  # for an ongoing payment
    received: date | None = None
    start: date | None = None
    until: date | None = None
    months: Fraction = Fraction(0)
    counted: Fraction = Fraction(0)
    in_kind: bool = False  # a payment in kind, at its stated value: a separate figure

    def to_dict(self) -> dict[str, Any]:
        return {"entry": self.entry, "role": self.role, "kind": self.kind, "in_kind": self.in_kind,
                "amount": float(self.amount),
                "period": self.period, "received": self.received.isoformat() if self.received else None,
                "from": self.start.isoformat() if self.start else None,
                "until": self.until.isoformat() if self.until else None,
                "months": round(float(self.months), 4), "counted": round(float(self.counted), 2)}


@dataclass
class Total:
    counted: list[Counted] = field(default_factory=list)
    unread: list[dict[str, Any]] = field(default_factory=list)
    expected: int = 0  # payments listed as expected, not yet received

    @property
    def exact(self) -> Fraction:
        """The total in money."""
        return sum((c.counted for c in self.counted if not c.in_kind), Fraction(0))

    @property
    def pounds(self) -> int:
        """Rounded to the nearest pound, a half pound up."""
        return _round(self.exact)

    @property
    def kind_exact(self) -> Fraction:
        """Payments in kind, at their stated values: never added to the total."""
        return sum((c.counted for c in self.counted if c.in_kind), Fraction(0))

    @property
    def kind_pounds(self) -> int:
        return _round(self.kind_exact)

    def entries(self, in_kind: bool) -> int:
        """How many payments or ongoing arrangements count something in the 12 months."""
        return sum(1 for c in self.counted if c.counted and c.in_kind == in_kind)


def _round(x: Fraction) -> int:
    return int(x + Fraction(1, 2)) if x >= 0 else -int(-x + Fraction(1, 2))


def is_earnings(category: str) -> bool:
    """The register's category 1, "Employment and earnings" (not 10 or 11)."""
    m = re.match(r"\s*(?:Category\s+)?(\d+)", category or "")
    return bool(m) and m.group(1) == "1"


def total(categories: list[dict[str, Any]], read_on: date) -> Total:
    """One member's outside earnings in the 12 months before ``read_on``'s month (see the module's docstring)."""
    w = window(read_on)
    out = Total()
    for c in categories:
        if not is_earnings(c.get("name") or ""):
            continue
        for parent in c.get("interests") or []:
            what = role(parent.get("interest") or "")
            kids = parent.get("childInterests") or []
            if not kids:
                # the role itself; its payments are listed under it. A sum in it with nothing listed is not read.
                if "£" in (parent.get("interest") or ""):
                    out.unread.append({"entry": parent.get("id"), "role": what,
                                       "text": first_line(_strip_payer(parent.get("interest") or "")),
                                       "why": "a sum in the entry itself, with no payment listed under it"})
                continue
            for kid in kids:
                _one(out, what, kid, w, parent.get("interest") or "")
    return out


def _strip_payer(text: str) -> str:
    """Leave out the payer's address: the payer line is not used for an unread entry's words."""
    return "\n".join(line for line in text.replace("\r", "").split("\n") if not line.startswith("Payer:"))


def _one(out: Total, what: str, kid: dict[str, Any], w: tuple[date, date], parent: str = "") -> None:
    text = (kid.get("interest") or "").strip()
    eid = kid.get("id")
    line = first_line(text)

    def unread(why: str) -> None:
        out.unread.append({"entry": eid, "role": what, "text": line, "why": why})

    if text.startswith("Payment expected:"):
        out.expected += 1
        return
    if text.startswith("Payment:"):
        found = _amount(text[len("Payment:"):])
        in_kind = found is None
        if in_kind:
            found = _in_kind(text, "Payment:")
            if isinstance(found, str):
                return unread(found)
        received = _date(_field(text, "Received on"))
        if received is None:
            return unread("no date received")
        counted = found[0] if w[0] <= received <= w[1] else Fraction(0)
        out.counted.append(Counted(eid, what, "payment", found[0], None, received=received, counted=counted,
                                   in_kind=in_kind))
        return
    if text.startswith("Remuneration:"):
        found = _amount(text[len("Remuneration:"):])
        in_kind = found is None
        if in_kind:
            found = _in_kind(text, "Remuneration:")
            if isinstance(found, str):
                return unread(found)
        period = _PERIOD.match(found[1])
        if period is None:
            return unread("not so much a month, a year, a quarter or a week")
        unit = period.group(1).lower()
        if not in_kind and _CONFLICT.search(re.split(r"[\r\n|]", found[1][period.end():])[0]):
            return unread("its note says the sum was backdated, has changed, is for another period or is not yet paid")
        # its own dates; else its role's ("Role …: X / From: … Until: …"); else, for the start, when it was registered
        start = _date(_field(text, "From")) or _date(_field(parent, "From")) or _date(_registered(text))
        if start is None:
            return unread("no date it started")
        until_text = _field(text, "Until") or _field(parent, "Until")
        until = _date(until_text) if until_text else w[1]
        if until is None:
            return unread("an end date that cannot be read")
        if until < start:
            return unread("its dates do not say which months it covers: it ends before the date it starts or was registered")
        months = months_covered(start, until, w)
        out.counted.append(Counted(eid, what, "ongoing", found[0], "year" if unit == "annum" else unit,
                                   start=start, until=until if until_text else None, months=months,
                                   counted=found[0] * PER_MONTH[unit] * months, in_kind=in_kind))
        return
    unread("not in a form the site reads")


def _in_kind(text: str, label: str) -> tuple[Fraction, str] | str:
    """A payment in kind's stated value and what follows it ("…, value £1,440"), or why it cannot be read. Its
    words and notes (all but the date it was registered) are read for the same warnings as an ongoing payment's."""
    body = text[len(label):]
    values = list(_VALUE.finditer(body))
    if not values:
        return "no sum of money and no value stated, as for shares or a payment in kind not yet valued"
    if len(values) > 1:
        return "more than one value stated, so which was received cannot be told"
    found = _amount(body[values[0].end():])
    if found is None:
        return "a value that is not a sum in pounds"
    if _CONFLICT.search(re.sub(r"\(Registered [^)]*\)", "", body)):
        return "its note says the value was backdated, has changed, is for another period or is not yet paid"
    return found


def _registered(text: str) -> str | None:
    m = re.search(r"\(Registered ([^)]*)\)", text)
    return m.group(1) if m else None


class Earnings:
    """Every sitting MP's total, from the copy of the register the update keeps, reloaded when it changes."""

    def __init__(self, data_dir: Path, enabled: bool = True):
        self.path = Path(data_dir) / FILE
        self.enabled = enabled
        self._seen: Any = None
        self._data: dict[str, Any] = {}
        self._totals: dict[str, Total] = {}

    def _load(self) -> None:
        try:
            seen: Any = self.path.stat().st_mtime_ns
        except OSError:
            seen = None
        if seen == self._seen:
            return
        try:
            data = json.loads(self.path.read_text()) if seen is not None else {}
        except (OSError, ValueError):
            return  # keep what was read before
        read_on = date.fromisoformat(data["read_on"]) if data.get("read_on") else None
        self._totals = {pid: total(m.get("categories") or [], read_on)
                        for pid, m in (data.get("members") or {}).items()} if read_on else {}
        self._data, self._seen = data, seen

    @property
    def version(self) -> Any:
        """Changes whenever the copy of the register does (for caching what is worked out from it)."""
        self._load()
        return self._seen

    def ready(self) -> bool:
        if not self.enabled:
            return False
        self._load()
        return bool(self._totals)

    def about(self) -> dict[str, Any]:
        self._load()
        read_on = date.fromisoformat(self._data["read_on"])
        start, end = window(read_on)
        return {"read_on": read_on.isoformat(), "from": start.isoformat(), "to": end.isoformat(),
                "definition": DEFINITION, "in_kind_definition": IN_KIND, "source": SOURCE}

    def for_person(self, person_id: str) -> dict[str, Any] | None:
        if not self.ready():
            return None
        t = self._totals.get(person_id)
        if t is None:
            return None
        mnis = (self._data["members"].get(person_id) or {}).get("mnis")
        return {**self.about(), "total": t.pounds, "payments": t.entries(False),
                "in_kind": t.kind_pounds, "in_kind_entries": t.entries(True),
                "expected": t.expected, "unread": t.unread,
                "official": f"https://members.parliament.uk/member/{mnis}/registeredinterests" if mnis else None}

    def worked(self, person_id: str) -> dict[str, Any] | None:
        """Each entry as counted, for checking (docs/research/earnings-check-2026-12.md)."""
        if not self.ready() or person_id not in self._totals:
            return None
        t = self._totals[person_id]
        return {"total": t.pounds, "exact": str(t.exact), "in_kind": t.kind_pounds, "in_kind_exact": str(t.kind_exact),
                "counted": [c.to_dict() for c in t.counted],
                "unread": t.unread, "expected": t.expected}

    def everyone(self) -> list[tuple[str, int, int]]:
        """(person id, total in pounds, entries not read) for every MP in the copy."""
        if not self.ready():
            return []
        return [(pid, t.pounds, len(t.unread)) for pid, t in self._totals.items()]

    def ids(self) -> list[str]:
        return list(self._totals) if self.ready() else []

    def table(self, found: dict[str, tuple[str, str | None]]) -> dict[str, Any]:
        """Every MP's total by name, each party's MPs, how many have any, total and average per MP, and all MPs'
        (``found``: each MP's name and latest party in the Commons, from the reference)."""
        from hansard.people import person_number, slug

        if not self.ready():
            return {"mps": []}
        mps = []
        for pid, t in self._totals.items():
            name, party = found.get(pid) or (self._data["members"][pid].get("name"), None)
            number = person_number(pid)
            if not name:
                continue
            mps.append({"number": number, "name": name, "slug": slug(name), "sort_name": name,
                        "party": party or "No party recorded", "total": t.pounds, "in_kind": t.kind_pounds,
                        "unread": t.unread})
        mps.sort(key=lambda m: m["name"])
        by_party: dict[str, list[dict[str, Any]]] = {}
        for m in mps:
            by_party.setdefault(m["party"], []).append(m)

        def summary(group: list[dict[str, Any]]) -> dict[str, Any]:
            money, kind = sum(m["total"] for m in group), sum(m["in_kind"] for m in group)
            return {"mps": len(group), "declaring": sum(1 for m in group if m["total"] > 0), "total": money,
                    "average": _round(Fraction(money, len(group))) if group else 0,
                    "in_kind_declaring": sum(1 for m in group if m["in_kind"] > 0), "in_kind": kind,
                    "in_kind_average": _round(Fraction(kind, len(group))) if group else 0}

        parties = [{"party": p, **summary(g)} for p, g in sorted(by_party.items())]
        return {**self.about(), "mps": mps, "parties": parties, "all": summary(mps)}
