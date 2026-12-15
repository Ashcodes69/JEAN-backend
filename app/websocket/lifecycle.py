import asyncio
import time

from app.services.sessions import delete_session, get_peer
from app.stores.memory import Session, sessions
from app.websocket.messages import safe_send_message

REASON_EXPIRED = "expired"
REASON_DISCONNECTED = "disconnected"
REASON_LEFT = "left"


async def close_session(session: Session, closer_role: str | None, reason: str) -> None:
    if session.state == "CLOSED":
        return
    session.state = "CLOSED"
    delete_session(session.session_id)

    if (
        session.expiry_task is not None
        and session.expiry_task is not asyncio.current_task()
    ):
        session.expiry_task.cancel()

    if reason == REASON_EXPIRED:
        await safe_send_message(session.creator, "SESSION_EXPIRED", {})

        if session.joiner is not None:
            await safe_send_message(session.joiner, "SESSION_EXPIRED", {})
    else:
        if closer_role is not None:
            peer = get_peer(session, closer_role)
            if peer is not None:
                await safe_send_message(peer, "PEER_LEFT", {"reason": reason})


async def expire_after(session_id: str) -> None:
    session = sessions.get(session_id)
    if session is None:
        return

    delay = max(0.0, session.expires_at - time.monotonic())
    await asyncio.sleep(delay)

    session = sessions.get(session_id)
    if session is None:
        return

    if session.state in {"WAITING", "PENDING"}:
        await close_session(session, None, REASON_EXPIRED)
