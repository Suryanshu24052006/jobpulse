"""Live updates. The browser keeps one connection open and we write to it."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends
from fastapi.responses import StreamingResponse

from .. import jobs
from ..db import SessionLocal
from ..security import current_user

router = APIRouter(prefix="/api", tags=["live"])


def signed_in_user_id(jobpulse_session: Annotated[str | None, Cookie()] = None) -> int:
    # Uses its own short session: a stream stays open for hours, and should not
    # hold a database connection all that time.
    with SessionLocal() as db:
        return current_user(db, jobpulse_session).id


async def stream(user_id: int) -> AsyncIterator[str]:
    client = jobs.listener()
    try:
        async with client.pubsub() as pubsub:
            await pubsub.subscribe(jobs.channel(user_id))
            yield ": connected\n\n"
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=15)
                # The comment line keeps proxies from closing a quiet connection.
                yield f"data: {message['data']}\n\n" if message else ": still here\n\n"
                await asyncio.sleep(0)
    finally:
        await client.aclose()


@router.get("/events")
async def events(user_id: Annotated[int, Depends(signed_in_user_id)]):
    return StreamingResponse(
        stream(user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
