from collections import deque
from dataclasses import dataclass, field

from fastapi import WebSocket

from app.stores.memory import Session


@dataclass
class Connection:
    websocket: WebSocket
    session: Session | None = None
    role: str | None = None
    
    recent: deque[float] = field(default_factory=deque)

    def forget_closed_session(self) -> None:
        if self.session is not None and self.session.state == "CLOSED":
            self.session = None
            self.role = None
