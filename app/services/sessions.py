import secrets
import time

from fastapi import WebSocket

from app.stores.memory import Session, sessions

PAIRING_TIMEOUT_SECONDS = 120


def create_session(creator: WebSocket) -> Session:
    session_id = secrets.token_urlsafe(nbytes=16)
    join_token = secrets.token_urlsafe(nbytes=32)
    state = "WAITING"
    expires_at = time.monotonic() + PAIRING_TIMEOUT_SECONDS

    session = Session(session_id, join_token, state, expires_at, creator)
    sessions[session_id] = session
    return session


def delete_session(session_id: str):
    sessions.pop(session_id, None)


def request_join(
    session_id: str, join_token: str, joiner: WebSocket, device_name: str
) -> str | None:
    session = sessions.get(session_id)

    if session is None:
        return "SESSION_NOT_FOUND"

    if time.monotonic() > session.expires_at:
        return "SESSION_NOT_FOUND"

    if not secrets.compare_digest(
        session.join_token.encode("utf-8"), join_token.encode("utf-8")
    ):
        return "INVALID_TOKEN"

    if session.state != "WAITING":
        return "SESSION_FULL"

    session.joiner = joiner
    session.device_name = device_name
    session.state = "PENDING"
    session.request_id = secrets.token_urlsafe(8)
    session.code = f"{secrets.randbelow(10000):04d}"

    return None


def respond_to_join(session: Session, request_id: str, accepted: bool) -> str | None:

    if session.state != "PENDING":
        return "NOT_ALLOWED"
    if session.request_id != request_id:
        return "NOT_ALLOWED"

    if accepted:
        session.state = "PAIRED"
        if session.expiry_task is not None:
            session.expiry_task.cancel()
    else:
        session.state = "CLOSED"
        if session.expiry_task is not None:
            session.expiry_task.cancel()
        delete_session(session.session_id)

    return None


def get_peer(session: Session, role: str) -> WebSocket | None:
    if role == "creator":
        return session.joiner
    if role == "joiner":
        return session.creator

    return None
