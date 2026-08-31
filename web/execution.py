"""Run blocking verification under a hard wall-clock deadline.

The web route must never leave the browser on "Verifying readings…"
indefinitely. This helper races three events:

    * engine completion
    * client disconnect (cancel)
    * the configured timeout

and returns ("ok" | "cancelled" | "timeout", result). Whoever wins first
dictates the HTTP outcome; on timeout/cancel nothing is ever reported as a
verification result (see ``web.schemas.RequestStatus``).

The engine runs in a worker thread via ``run_in_executor`` so the event loop
stays responsive. CPython cannot force-kill a running thread; for true
termination of a blocked engine use ``SOILVERIFY_ENGINE_MODE=process`` (the
service then runs the pipeline in a disposable subprocess whose ``cancel()``
terminates it).
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

from web.services.base import VerificationService


def _poll(check: Callable[[], Awaitable[bool]]) -> asyncio.Task:
    async def _loop(check: Callable[[], Awaitable[bool]]) -> bool:
        while True:
            if await check():
                return True
            await asyncio.sleep(0.05)

    return asyncio.ensure_future(_loop(check))


async def run_under_deadline(
    service: VerificationService,
    request,
    timeout: float,
    is_disconnected: Callable[[], Awaitable[bool]],
) -> tuple[str, object]:
    """Await ``service.verify(request)`` within ``timeout`` seconds.

    Returns ``("ok", response)``, ``("cancelled", None)`` or
    ``("timeout", None)``. Exceptions raised by the engine propagate, so a
    hung or failed engine never appears as a verification result.
    """
    loop = asyncio.get_running_loop()
    # run_in_executor already returns an asyncio.Future; awaiting it never
    # blocks the event loop.
    engine = loop.run_in_executor(None, service.verify, request)
    disconnect = _poll(is_disconnected)

    done, pending = await asyncio.wait(
        {engine, disconnect},
        timeout=timeout,
        return_when=asyncio.FIRST_COMPLETED,
    )
    # Cancel whatever is still outstanding. The disconnect poller only matters
    # if it wins the race; once the engine has finished it is never awaited to
    # completion (its outcome is irrelevant).
    for task in pending:
        task.cancel()

    if engine in done and not engine.cancelled():
        exc = engine.exception()
        if exc is not None:
            raise exc
        return ("ok", engine.result())

    if disconnect in done:
        service.cancel()
        return ("cancelled", None)

    # The deadline fired: no result exists. The engine thread (or subprocess)
    # is abandoned; subprocess isolation actually terminates it via cancel().
    service.cancel()
    return ("timeout", None)