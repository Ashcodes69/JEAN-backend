from dataclasses import dataclass

from fastapi import WebSocket

from app.stores.memory import Session


@dataclass
class Connection:
    websocket: WebSocket
    session: Session | None = None
    role: str | None = None

    def forget_closed_session(self) -> None:
        if self.session is not None and self.session.state == "CLOSED":
            self.session = None
            self.role = None
