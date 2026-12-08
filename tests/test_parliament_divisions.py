"""The link to a division on votes.parliament.uk, looked up once (docs/DECISIONS.md, 89)."""

from __future__ import annotations

import httpx

from hansard.sources.parliament_divisions import page_url


def test_the_division_id_is_looked_up_once_and_kept(tmp_path):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "commonsvotes" in request.url.host:
            return httpx.Response(200, json=[{"DivisionId": 1116, "Number": 91}, {"DivisionId": 1115, "Number": 90}])
        return httpx.Response(200, json=[{"divisionId": 2500, "number": 3}])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cache = tmp_path / "parliament_divisions.json"
    assert page_url("commons", "2021-10-20", 91, cache, client=client) == \
        "https://votes.parliament.uk/Votes/Commons/Division/1116"
    assert page_url("commons", "2021-10-20", 90, cache, client=client) == \
        "https://votes.parliament.uk/Votes/Commons/Division/1115"
    assert len(calls) == 1 and "startDate=2021-10-20" in calls[0]  # the day's ids kept
    assert page_url("commons", "2021-10-20", 7, cache, client=client) is None  # not on that day
    assert page_url("lords", "2021-10-20", 3, cache, client=client) == "https://votes.parliament.uk/Votes/Lords/Division/2500"
    assert page_url("nowhere", "2021-10-20", 3, cache, client=client) is None


def test_a_failed_lookup_gives_nothing_and_is_asked_again(tmp_path):
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json=[{"DivisionId": 9, "Number": 1}])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cache = tmp_path / "ids.json"
    assert page_url("commons", "2024-01-01", 1, cache, client=client) is None
    assert page_url("commons", "2024-01-01", 1, cache, client=client).endswith("/Division/9")
