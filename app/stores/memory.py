import asyncio
from dataclasses import dataclass

from fastapi import WebSocket


@dataclass
class Session:
    session_id: str
    join_token: str
    state: str
    expires_at: float
    creator: WebSocket

    joiner: WebSocket | None = None
    request_id: str | None = None
    code: str | None = None
    device_name: str | None = None

    expiry_task: asyncio.Task | None = None


sessions: dict[str, Session] = {}
