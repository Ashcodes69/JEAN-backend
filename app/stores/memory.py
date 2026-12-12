from dataclasses import dataclass

from fastapi import WebSocket


@dataclass
class Session:
    session_id: str
    join_token: str
    state: str
    expires_at: float
    creator: WebSocket

sessions: dict[str, Session] = {}