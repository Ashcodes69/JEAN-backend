import secrets
import time

from fastapi import WebSocket

from app.stores.memory import Session, sessions


def create_session(creator: WebSocket) -> Session:
    session_id = secrets.token_urlsafe(nbytes=16)
    join_token = secrets.token_urlsafe(nbytes=32)
    state = "WAITING"
    expires_at = time.monotonic() + 120

    session = Session(session_id, join_token, state, expires_at, creator)
    sessions[session_id] = session
    return session


def delete_session(session_id: str):
    sessions.pop(session_id, None)
