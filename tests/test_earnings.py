"""MPs' outside earnings in the last 12 months, from the register as the Members API gives it (the research plan of
8 December 2026, M5; docs/DECISIONS.md, 95). The entries below are real ones, as read on 8 December 2026, and the
totals are those worked out by hand in docs/research/earnings-check-2026-12.md."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from fractions import Fraction

import httpx
import pytest
from fastapi.testclient import TestClient

from hansard.earnings import DEFINITION, Earnings, months_covered, total, window
from hansard.sources.earnings import FILE, refresh
from tests.conftest import BENN, CAMERON

from .test_api import make_app

READ_ON = date(2026, 12, 8)


def entry(parent: str, *kids: str, iid: int = 1) -> dict:
    return {"id": iid, "interest": parent,
            "childInterests": [{"id": iid * 100 + n, "interest": k} for n, k in enumerate(kids)]}


def earnings(*entries: dict) -> list[dict]:
    return [{"id": 12, "name": "1. Employment and earnings", "interests": list(entries)}]


FREEMAN = earnings(
    entry("Role, work or services: Science and Technology Advisor, The Pioneer Group\r\nFrom: 22 May 2024. Until: 31 "
          "May 2026.\r\n(Registered 26 July 2024)",
          "Remuneration: £5,000 a month \r\nFrom: 1 August 2024.\r\n(Registered 26 July 2024)", iid=7605),
    entry("Role, work or services: Chairman of Advisory Board, Nodenza Venture Partners\r\nFrom: 20 May 2024.",
          "Remuneration: £1,500 a month Nodenza Venture Partners will meet the cost of any travel and other expenses "
          "arising from this role.\r\nFrom: 1 August 2024.", iid=7603),
    entry("Role, work or services: Advisor\r\nFrom: 16 October 2024. Until: 31 March 2026.",
          "Remuneration: £3,000 a month \r\nFrom: 16 October 2024. Until: 31 March 2026.\r\n(Registered 13 November "
          "2024)", iid=11256),
    entry("Role, work or services: Advisory Board, Science, Innovation and Technology\r\nFrom: 1 December 2024.",
          "Remuneration: £1,000 a month Payments have yet to start.\r\nFrom: 1 December 2024.", iid=11422),
    entry("Role, work or services: Advisor to the Board of Trustees\r\nFrom: 14 February 2025.",
          "Remuneration: £3,000 a month \r\nFrom: 14 February 2025.\r\n(Registered 20 February 2025)", iid=11842),
    entry("Role, work or services: Speaker at the Oxford Global CEO Programme 2025",
          "Payment: £5,000 \r\nReceived on: 12 December 2025. Hours: 2 hrs.\r\n(Registered 29 December 2025)",
          iid=14216),
    entry("Role, work or services: Adviser\r\nFrom: 1 June 2026.",
          "Remuneration: £5,000 a month \r\nFrom: 1 June 2026.\r\n(Registered 17 September 2026)", iid=16992),
)


def test_the_12_months_are_whole_calendar_months_before_the_reading():
    assert window(READ_ON) == (date(2025, 12, 1), date(2026, 11, 30))
    assert window(date(2027, 1, 1)) == (date(2026, 1, 1), date(2026, 12, 31))
    w = window(READ_ON)
    assert months_covered(date(2020, 1, 1), date(2030, 1, 1), w) == 12
    assert months_covered(date(2026, 2, 2), date(2030, 1, 1), w) == 9 + Fraction(27, 28)  # Sir Andrew Mitchell
    assert months_covered(date(2025, 10, 9), date(2026, 10, 9), w) == 10 + Fraction(9, 31)
    assert months_covered(date(2024, 1, 1), date(2025, 11, 25), w) == 0


def test_ongoing_payments_count_for_the_months_they_cover_and_their_roles_dates_bound_them():
    t = total(FREEMAN, READ_ON)
    # 6 months of £5,000 to the role's end, 12 of £1,500, 4 of £3,000, 12 of £3,000, £5,000 received and 6
    # months of £5,000 from June: George Freeman's, worked by hand
    assert t.pounds == 131_000
    assert [u["entry"] for u in t.unread] == [1142200]  # "Payments have yet to start": not guessed
    assert "not yet paid" in t.unread[0]["why"]


def test_payments_count_when_received_in_the_12_months_and_expected_ones_do_not():
    t = total(earnings(entry(
        "Role, work or services: Presenter\r\nPayer: GB News Ltd, an address\r\n(Registered 22 July 2024)",
        "Payment: £45,480 \r\nReceived on: 28 November 2025. Hours: 12 hrs.\r\n(Registered 1 December 2025)",
        "Payment expected: £37,246.80 \r\nCompleted or provided on: 10 December 2025. Hours: 12 hrs.",
        "Payment: £37,246.80 \r\nReceived on: 19 December 2025. Hours: 12 hrs.\r\n(Registered 5 January 2026)",
        "Payment: £2,000 \r\nReceived on: 3 December 2026. Hours: 2 hrs.")), READ_ON)
    assert t.exact == Fraction("37246.80") and t.pounds == 37_247 and t.expected == 1 and not t.unread


def test_conflicting_notes_and_dates_are_named_not_guessed():
    t = total(earnings(
        entry("Role, work or services: Senior Advisor\r\nFrom: 8 July 2025.",
              "Remuneration: £1,096,544.13 a year This amount … is for services provided for the first 6 months "
              "period of the contract (i.e. July - December 2025)\r\nFrom: 8 July 2025."),
        entry("Role, work or services: NHS surgeon\r\nUntil: 1 October 2025.",
              "Remuneration: £2,065 a month \r\nFrom: 6 April 2026.\r\n(Registered 22 March 2026)"),
        entry("Role, work or services: Senior Parliamentary Researcher\r\nUntil: 19 June 2026.",
              "Remuneration: £4,556.33 a month \r\nUntil: 19 June 2026.\r\n(Registered 13 July 2026)"),
        entry("Role, work or services: Director", "Remuneration: £100 an hour \r\nFrom: 1 January 2025.")),
        READ_ON)
    assert t.pounds == 0 and t.kind_pounds == 0 and len(t.unread) == 4


# real entries in kind, as read on 8 December 2026 (payers' addresses left out), worked by hand in
# docs/research/earnings-check-2026-12.md
IN_KIND = earnings(
    entry("Role, work or services: Speaking engagement\r\nFrom: 10 September 2026. Until: 11 September 2026.\r\n"
          "Payer: Boodles, an address",
          "Payment: Purchase of 72 copies of my recently published book, value £1,440 \r\nWork or services: Speaking "
          "engagement \r\nReceived on: 14 September 2026. Hours: 1.5 hrs Speaking engagement at Boodles on "
          "10/9/26.\r\n(Registered 6 October 2026)", iid=17116),
    entry("Role, work or services: Strategy Adviser\r\nFrom: 16 June 2025.",
          "Payment: Return flights (£6,419.87), accommodation (approx. £1,980), transfers (approx. £433) and food "
          "(approx. £185), value £9,017.87 \r\nReceived on: 14 April 2026. Hours: This registration only relates to "
          "travel and accommodation expenses paid for attending a conference.\r\n(Registered 8 May 2026)", iid=12767),
    entry("Role, work or services: Partner\r\n(Registered 1 May 2015)",
          "Remuneration: The use of a car belonging to the partnership (value as at 29 September 2026), value £14,000 "
          "a year \r\nHours: 223 hrs a year maximum \r\n(Registered 1 May 2015; updated 19 March 2014 and 18 October "
          "2026)", iid=4707),
    entry("Role, work or services: Senior Advisor\r\nFrom: 9 October 2025.",
          "Remuneration: 3,547 shares in total over the year, based on a vesting schedule. Amount of payment below is "
          "based on the private market valuation of the Company at commencement of contract. Value calculated in USD "
          "and converted to GBP at current market rate, value £373,000 a year \r\nFrom: 26 September 2025. Until: 26 "
          "September 2026.\r\nHours: 70 hrs a year Estimated and approximate hours \r\nDonated to: a charity",
          iid=13630),
    entry("Role, work or services: Member of the advisory board\r\nFrom: 1 July 2025.",
          "Payment: Attending a Sulnox Advisory Board Meeting, value £1,511.51 \r\nReceived on: 17 July 2026. Hours: "
          "5.5 hrs The payment includes costs of flights (£1,110.15), accommodation (£202.41) and airport transfer "
          "payment (£198.95) which has yet to be paid, but I have provided payment details and it is expected this "
          "will also be covered.", iid=12733),
    entry("Role, work or services: Non executive director\r\nFrom: 18 November 2025.",
          "Remuneration: Growth shares relating to the business, number still to be determined. This is in lieu of "
          "payment until such time as the company achieves financial targets that set the threshold for "
          "remuneration. (The contract was signed on the 18th November, but the terms are backdated to the 22 "
          "September.), value £0 a year \r\nFrom: 18 November 2025.", iid=13941),
    entry("Role, work or services: Advisor", "Remuneration: Share options, number to be agreed \r\nFrom: 1 May 2026.",
          iid=5),
    entry("Role, work or services: Advisor", "Payment: Hospitality, value £200, value £300 \r\nReceived on: 1 May 2026.",
          iid=6),
    entry("Role, work or services: Speaker", "Payment: £1,000 \r\nReceived on: 1 May 2026.", iid=7),
)


def test_payments_in_kind_are_a_separate_figure_at_their_stated_value():
    t = total(IN_KIND, READ_ON)
    assert t.pounds == 1_000  # in money: only the £1,000
    # the books, the flights, the car's 12 months and 9 months and 26 days of the shares' year
    assert t.kind_exact == 1440 + Fraction("9017.87") + 14000 + Fraction(373000, 12) * (9 + Fraction(26, 30))
    assert t.kind_pounds == 331_147 and t.entries(True) == 4 and t.entries(False) == 1
    assert [u["entry"] for u in t.unread] == [1273300, 1394100, 500, 600]
    assert "not yet paid" in t.unread[0]["why"] and "backdated" in t.unread[1]["why"]
    assert "no value" in t.unread[2]["why"] and "more than one value" in t.unread[3]["why"]
    assert all("address" not in u["text"] for u in t.unread)  # the payer's address is never shown


def test_only_the_employment_and_earnings_category_counts():
    cats = [*FREEMAN, {"name": "2. (b) Any other support not included in Category 2(a)", "interests": [
        entry("Name of donor: Someone", "Payment: £50,000 \r\nReceived on: 1 March 2026.")]},
            {"name": "10. Family members engaged in lobbying", "interests": [
                entry("x", "Payment: £9,999 \r\nReceived on: 1 March 2026.")]}]
    assert total(cats, READ_ON).pounds == 131_000


def test_a_quarter_from_part_way_through_a_month():
    # Richard Tice's management fee: £9,005.94 a quarter from 31 December 2025
    t = total(earnings(entry("Role, work or services: Non Executive Director",
                             "Remuneration: £9,005.94 a quarter (management fee)\r\nFrom: 31 December 2025.")),
              READ_ON)
    assert t.exact == Fraction("9005.94") / 3 * (11 + Fraction(1, 31)) and t.pounds == 33_119


def test_the_weekly_reading_keeps_the_last_copy_of_any_that_fail(tmp_path):
    value = json.loads(json.dumps(FREEMAN))
    value[0]["interests"].append({"id": 9, "interest": "gone", "deletedWhen": "2026-01-01", "childInterests": []})

    def answer(request: httpx.Request) -> httpx.Response:
        if "/2/" in request.url.path:
            return httpx.Response(500)
        return httpx.Response(200, json={"value": value})

    path, pauses = tmp_path / FILE, []
    mps = [("uk.org.publicwhip/person/1", "1", "One"), ("uk.org.publicwhip/person/2", "2", "Two")]
    now = datetime(2026, 12, 8, 6, tzinfo=UTC)
    client = httpx.Client(transport=httpx.MockTransport(answer))
    out = refresh(path, mps, client=client, sleep=pauses.append, now=now)
    assert out == {"updated": True, "mps": 1, "failed": 1} and len(pauses) == 2
    data = json.loads(path.read_text())
    assert data["read_on"] == "2026-12-08" and list(data["members"]) == ["uk.org.publicwhip/person/1"]
    assert all(i["id"] != 9 for i in data["members"]["uk.org.publicwhip/person/1"]["categories"][0]["interests"])
    assert refresh(path, mps, client=client, now=now)["updated"] is False  # weekly
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(ValueError):
        refresh(path, mps, client=failing, force=True, sleep=lambda s: None, now=now)
    assert json.loads(path.read_text()) == data  # kept


@pytest.fixture()
def site(indexed_settings, tmp_path):
    path = indexed_settings.data_dir / FILE
    data = {"read_on": READ_ON.isoformat(), "fetched": "2026-12-08T06:00:00+00:00",
            "source": "UK Parliament Members API",
            "members": {BENN: {"name": "Hilary Benn", "mnis": "413", "categories": FREEMAN},
                        CAMERON: {"name": "David Cameron", "mnis": "8", "categories": earnings(IN_KIND[0]["interests"][0])}}}
    path.write_text(json.dumps(data))
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False, pages=True)
    yield TestClient(app)
    path.unlink(missing_ok=True)


def test_the_member_page_and_the_interests_page(site):
    client = site
    mine = client.get("/api/people/10669?part=interests").json()["earnings"]
    assert mine["total"] == 131_000 and mine["from"] == "2025-12-01" and mine["to"] == "2026-11-30"
    assert mine["definition"] == DEFINITION and len(mine["unread"]) == 1
    assert mine["in_kind"] == 0 and mine["in_kind_entries"] == 0
    assert mine["official"] == "https://members.parliament.uk/member/413/registeredinterests"
    person = client.get("/people/10669/hilary-benn").text
    assert "Outside earnings in the last 12 months" in person and "£131,000" in person
    assert "Payments have yet to start" in person  # the entry not read, named in the register's words
    d = client.get("/api/interests/earnings").json()
    assert d["all"] == {"mps": 2, "declaring": 1, "total": 131_000, "average": 65_500,
                        "in_kind_declaring": 1, "in_kind": 1_440, "in_kind_average": 720}
    assert sum(p["mps"] for p in d["parties"]) == 2
    page = client.get("/interests")
    assert page.status_code == 200 and "data-sortable" in page.text
    text = page.text
    for expected in ("£131,000", "£65,500", "1 of 2 MPs", "Entries not read", "1 December 2025 to 30 November 2026",
                     "not a finding of wrongdoing", "Members API", "£1,440 for 1 MP", "Payments in kind are shown "
                     "separately"):
        assert expected in text, expected
    for word in ("top earner", "highest", "richest", "influence", "ranked", "ranking"):
        assert not re.search(rf"\b{word}", text.lower()), word  # a sortable table, nothing more
    assert "/interests</loc>" in client.get("/sitemap-people.xml").text
    cameron = client.get("/api/people/10777?part=interests").json()["earnings"]
    assert cameron["total"] == 0 and cameron["in_kind"] == 1_440 and cameron["in_kind_entries"] == 1


def test_when_the_setting_is_off_nothing_is_shown(indexed_settings, tmp_path):
    import dataclasses

    path = indexed_settings.data_dir / FILE
    path.write_text(json.dumps({"read_on": "2026-12-08", "members": {BENN: {"name": "x", "categories": FREEMAN}}}))
    try:
        off = dataclasses.replace(indexed_settings, raw={**indexed_settings.raw, "earnings": {"shown": False}})
        app, _, _ = make_app(off, tmp_path, auth=False, pages=True)
        client = TestClient(app)
        assert client.get("/interests").status_code == 404
        assert client.get("/api/interests/earnings").status_code == 404
        assert client.get("/api/people/10669?part=interests").json()["earnings"] is None
        assert Earnings(indexed_settings.data_dir, enabled=False).for_person(BENN) is None
    finally:
        path.unlink(missing_ok=True)
