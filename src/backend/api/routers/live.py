"""WS /ws/meetings/{id}/live: the app sends {"type": "pause" | "resume" | "stop"};
the server sends envelopes {type, meeting_id, seq, at, data} (see docs/api-contract.md)."""

import asyncio
import json
from contextlib import suppress

from fastapi import APIRouter, WebSocket

from ...core.clock import now
from ...core.errors import AppError
from ...services.live_meeting import LiveSession
from ..deps import ContainerDep

router = APIRouter(tags=["live"])


async def _read_commands(websocket: WebSocket, live: LiveSession) -> None:
    """Returns when the app disconnects."""
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if message["type"] != "websocket.receive" or not message.get("text"):
            continue
        with suppress(json.JSONDecodeError):
            command = json.loads(message["text"])
            if isinstance(command, dict):
                live.handle(command.get("type"))


@router.websocket("/ws/meetings/{meeting_id}/live")
async def live_meeting(websocket: WebSocket, meeting_id: str, c: ContainerDep):
    await websocket.accept()
    try:
        live = c.live.open(meeting_id, websocket.send_json)
    except AppError as exc:
        error = {"code": exc.code, "message": exc.message}
        await websocket.send_json({"type": "error", "meeting_id": meeting_id, "seq": 0, "at": now(), "data": error})
        await websocket.close(code=1008)
        return

    commands = asyncio.create_task(_read_commands(websocket, live))
    try:
        await live.run(until=commands)
    finally:
        commands.cancel()
        await asyncio.gather(commands, return_exceptions=True)
        with suppress(Exception):
            await websocket.close()
