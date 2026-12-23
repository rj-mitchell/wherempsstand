"""How many requests are worked on at once, and whether the site is stuck (docs/DECISIONS.md, 98).

Each page is built on one of the server's 40 threads. A crawler opening many slow pages together could take them all,
so that nothing else was answered, the health check included, and the watchdog restarted a site that was only busy. So
at most ``AT_ONCE`` requests are worked on at a time and the rest wait their turn, which leaves threads for the
briefings being written (they have their own limit) and for the site's own files. One that has waited ``LONGEST_WAIT``
is told the site is busy.

The health check answers without a thread, so a busy site is a healthy one. A site that is stuck is not: when every
place is taken and none has come free for ``STUCK_AFTER`` seconds, the check fails, the watchdog restarts the site, and
the log says what each thread was doing, by function and line, with no address, question or name.
"""

from __future__ import annotations

import asyncio
import faulthandler
import logging
import sys
import time
from collections.abc import Callable
from typing import TextIO

from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger(__name__)

AT_ONCE = 24
LONGEST_WAIT = 30.0
STUCK_AFTER = 60.0
# not counted: the check itself, briefings (at most ``briefings_at_once``, and each holds its answer open while it is
# written) and the built app's files
_APART = ("/api/health", "/api/ask", "/assets/", "/family/")


class Crowd:
    """The places, and when one was last given back. Used on the server's event loop only."""

    def __init__(self, at_once: int = AT_ONCE, longest_wait: float = LONGEST_WAIT, stuck_after: float = STUCK_AFTER,
                 clock: Callable[[], float] = time.monotonic, notes: TextIO | None = None) -> None:
        self.at_once, self.longest_wait, self.stuck_after = at_once, longest_wait, stuck_after
        self._clock, self._notes = clock, notes
        self._places = asyncio.Semaphore(at_once)
        self._taken = 0
        self._moved = clock()  # when a place was last taken or given back
        self._noted = False

    async def enter(self) -> bool:
        try:
            await asyncio.wait_for(self._places.acquire(), self.longest_wait)
        except TimeoutError:
            return False
        self._taken += 1
        self._moved = self._clock()
        return True

    def leave(self) -> None:
        self._taken -= 1
        self._moved = self._clock()
        self._noted = False
        self._places.release()

    def stuck(self) -> bool:
        """Whether every place is taken and none has come free for ``stuck_after`` seconds. The first time it is so,
        the log is told what every thread is doing."""
        if self._taken < self.at_once or self._clock() - self._moved < self.stuck_after:
            return False
        if not self._noted:
            self._noted = True
            log.error("stuck: %d requests in progress and none finished for %d seconds; every thread follows",
                      self._taken, self._clock() - self._moved)
            faulthandler.dump_traceback(file=self._notes or sys.__stderr__, all_threads=True)
        return True


class Places:
    """Gives each request a place before it is worked on. Plain ASGI. The place is given back when the answer starts to
    be sent: the page is built by then, and a reader on a slow line should not hold it."""

    def __init__(self, app: ASGIApp, crowd: Crowd) -> None:
        self.app, self.crowd = app, crowd

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(_APART):
            await self.app(scope, receive, send)
            return
        if not await self.crowd.enter():
            words = "The site is very busy. Please try again in a moment."
            headers = {"Retry-After": "30", "Cache-Control": "no-store"}
            busy = (JSONResponse({"detail": words}, 503, headers) if scope["path"].startswith("/api/")
                    else PlainTextResponse(words, 503, headers))
            await busy(scope, receive, send)
            return
        held = True

        def give_back() -> None:
            nonlocal held
            if held:
                held = False
                self.crowd.leave()

        async def sending(message: Message) -> None:
            if message["type"] == "http.response.start":
                give_back()
            await send(message)

        try:
            await self.app(scope, receive, sending)
        finally:
            give_back()
