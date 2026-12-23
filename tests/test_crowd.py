"""How many requests are worked on at once, and when the health check says the site is stuck (hansard/api/crowd.py;
docs/DECISIONS.md, 98)."""

from __future__ import annotations

import asyncio
import logging
import threading

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from hansard.api.crowd import Crowd, Places

from .test_api import make_app


class Time:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def site(crowd: Crowd):
    """A site with a page that takes as long as the test likes, and the health check as the app has it."""
    app, done = FastAPI(), threading.Event()

    @app.get("/slow")
    def slow():
        done.wait(20)
        return {"ok": True}

    @app.get("/broken")
    def broken():
        raise RuntimeError("no page")

    @app.get("/api/health")
    async def health():
        return JSONResponse({"ok": not crowd.stuck()}, status_code=503 if crowd.stuck() else 200)

    app.add_middleware(Places, crowd=crowd)
    return app, done


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://site")


async def until(true) -> None:
    for _ in range(400):
        if true():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("it never happened")


def test_more_slow_pages_than_threads_leave_the_health_check_answering():
    """The night of 22 December 2026: 60 slow pages at once, with 40 threads."""
    crowd = Crowd()
    app, done = site(crowd)

    async def run():
        async with client(app) as c:
            pages = [asyncio.create_task(c.get("/slow")) for _ in range(60)]
            await until(lambda: crowd._taken == crowd.at_once)
            answer = await asyncio.wait_for(c.get("/api/health"), 2)
            done.set()
            return answer.status_code, [r.status_code for r in await asyncio.gather(*pages)]

    health, pages = asyncio.run(run())
    assert health == 200, "busy, not stuck"
    assert pages == [200] * 60, "every page is answered once its turn comes"
    assert crowd._taken == 0


def test_a_request_that_waits_too_long_is_told_the_site_is_busy():
    crowd = Crowd(at_once=1, longest_wait=0.05)
    app, done = site(crowd)

    async def run():
        async with client(app) as c:
            first = asyncio.create_task(c.get("/slow"))
            await until(lambda: crowd._taken == 1)
            page, api = await c.get("/slow"), await c.get("/api/anything")
            done.set()
            return (await first).status_code, page, api, (await c.get("/slow")).status_code

    first, page, api, after = asyncio.run(run())
    assert (first, page.status_code, api.status_code, after) == (200, 503, 503, 200)
    assert page.headers["retry-after"] == "30" and "very busy" in page.text and "very busy" in api.json()["detail"]


def test_a_page_that_fails_gives_its_place_back():
    crowd = Crowd(at_once=1, longest_wait=0.05)
    app, _ = site(crowd)

    async def run():
        async with client(app) as c:
            return [(await c.get("/broken")).status_code for _ in range(3)]

    assert asyncio.run(run()) == [500, 500, 500]
    assert crowd._taken == 0


def test_a_stuck_site_fails_the_check_and_the_log_says_what_each_thread_was_doing(tmp_path, caplog):
    clock = Time()
    with open(tmp_path / "notes", "w+") as notes, caplog.at_level(logging.ERROR):
        crowd = Crowd(at_once=2, stuck_after=60, clock=clock, notes=notes)
        app, done = site(crowd)

        async def run():
            async with client(app) as c:
                pages = [asyncio.create_task(c.get("/slow")) for _ in range(2)]
                await until(lambda: crowd._taken == 2)
                clock.now = 59
                before = (await c.get("/api/health")).status_code
                clock.now = 61
                stuck = [(await c.get("/api/health")).status_code for _ in range(2)]
                done.set()
                await asyncio.gather(*pages)
                return before, stuck, (await c.get("/api/health")).status_code

        assert asyncio.run(run()) == (200, [503, 503], 200)
        notes.seek(0)
        said = notes.read()
    assert "in slow" in said, "each thread's functions are named"
    assert said.count("Current thread") == 1 and len(caplog.records) == 1, "told once, not at every check"


def test_the_site_limits_its_pages_and_its_health_check_needs_no_thread(indexed_settings, tmp_path):
    app, _, _ = make_app(indexed_settings, tmp_path, auth=False)
    assert app.user_middleware[0].cls is Places, "outermost: a request waits before anything is done for it"
    health = next(r for r in app.routes if getattr(r, "path", "") == "/api/health")
    assert asyncio.iscoroutinefunction(health.endpoint)
