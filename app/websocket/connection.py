from dataclasses import dataclass

from fastapi import WebSocket

from app.stores.memory import Session


@dataclass
class Connection:
    websocket: WebSocket
    session: Session | None = None
    role: str | None = None
