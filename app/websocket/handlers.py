import asyncio

from fastapi import WebSocket

from app.core.config import ICE_SERVERS
from app.core.limits import check_session_creation_limit
from app.schemas.protocol import Message
from app.services.sessions import (
    PAIRING_TIMEOUT_SECONDS,
    create_session,
    get_peer,
    request_join,
    respond_to_join,
)
from app.stores.memory import sessions
from app.websocket.connection import Connection
from app.websocket.lifecycle import REASON_LEFT, close_session, expire_after
from app.websocket.messages import safe_send_message, send_error, send_message

JOIN_ERROR_MESSAGES = {
    "SESSION_NOT_FOUND": "Session not found or expired",
    "INVALID_TOKEN": "Invalid join token",
    "SESSION_FULL": "Session is already full",
}
MAX_SDP_LENGTH = 50_000


async def handle_create_session(conn: Connection, message: Message) -> None:
    if conn.role is not None:
        await send_error(conn.websocket, "NOT_ALLOWED", "Session already exists")
        return

    ip = conn.websocket.client.host if conn.websocket.client else "unknown"
    if not check_session_creation_limit(ip):
        await send_error(conn.websocket, "RATE_LIMITED", "too many seasons created")
        return

    conn.session = create_session(conn.websocket)

    conn.session.expiry_task = asyncio.create_task(
        expire_after(conn.session.session_id)
    )

    conn.role = "creator"

    await send_message(
        conn.websocket,
        "SESSION_CREATED",
        {
            "sessionId": conn.session.session_id,
            "joinToken": conn.session.join_token,
            "expiresIn": PAIRING_TIMEOUT_SECONDS,
        },
    )


async def handle_join_session(conn: Connection, message: Message) -> None:

    if conn.role is not None:
        await send_error(
            conn.websocket,
            "NOT_ALLOWED",
            "you already assigned a role in the session",
        )
        return
    session_id = message.payload.get("sessionId")
    join_token = message.payload.get("joinToken")
    device_name = message.payload.get("deviceName")

    if not (
        isinstance(session_id, str)
        and isinstance(join_token, str)
        and isinstance(device_name, str)
        and device_name.strip() != ""
        and len(device_name) <= 32
    ):
        await send_error(conn.websocket, "BAD_MESSAGE", "you cant join this session")
        return

    error = request_join(session_id, join_token, conn.websocket, device_name)
    if error is not None:
        await send_error(
            conn.websocket,
            error,
            JOIN_ERROR_MESSAGES.get(error, "Unable to join session"),
        )
        return

    conn.session = sessions[session_id]
    conn.role = "joiner"

    await send_message(conn.websocket, "JOIN_PENDING", {"code": conn.session.code})
    await safe_send_message(
        conn.session.creator,
        "JOIN_REQUEST",
        {
            "code": conn.session.code,
            "requestId": conn.session.request_id,
            "deviceName": conn.session.device_name,
        },
    )


async def handle_join_response(conn: Connection, message: Message) -> None:
    if conn.role != "creator" or conn.session is None:
        await send_error(
            conn.websocket,
            "NOT_ALLOWED",
            "you are not the creator or this session is no more",
        )
        return

    request_id = message.payload.get("requestId")
    accepted = message.payload.get("accepted")

    if not (isinstance(request_id, str) and isinstance(accepted, bool)):
        await send_error(conn.websocket, "BAD_MESSAGE", "problem in request payload")
        return

    joiner = conn.session.joiner

    error = respond_to_join(conn.session, request_id, accepted)
    if error:
        await send_error(conn.websocket, error, "unable to respond to join request")
        return

    if accepted:
        await send_message(
            conn.websocket,
            "PEER_JOINED",
            {"role": "creator", "iceServers": ICE_SERVERS},
        )

        await safe_send_message(
            joiner, "PEER_JOINED", {"role": "joiner", "iceServers": ICE_SERVERS}
        )

    else:
        await safe_send_message(joiner, "JOIN_REJECTED", {})

        await joiner.close()
        conn.session = None
        conn.role = None


async def get_relay_target(
    conn: Connection, allowed_roles: set[str]
) -> WebSocket | None:
    if (
        conn.session is None
        or conn.session.state != "PAIRED"
        or conn.role not in allowed_roles
    ):
        await send_error(conn.websocket, "NOT_ALLOWED", "Not allowed right now")
        return None

    return get_peer(conn.session, conn.role)


async def handle_offer(conn: Connection, message: Message) -> None:
    target = await get_relay_target(conn, {"creator"})
    if target is None:
        return
    sdp = message.payload.get("sdp")

    if not (isinstance(sdp, str) and 0 < len(sdp) <= MAX_SDP_LENGTH):
        await send_error(conn.websocket, "BAD_MESSAGE", "sdp is not matched")
        return

    await safe_send_message(target, "OFFER", {"sdp": sdp})


async def handle_answer(conn: Connection, message: Message) -> None:
    target = await get_relay_target(conn, {"joiner"})
    if target is None:
        return
    sdp = message.payload.get("sdp")

    if not (isinstance(sdp, str) and 0 < len(sdp) <= MAX_SDP_LENGTH):
        await send_error(conn.websocket, "BAD_MESSAGE", "sdp is not matched")
        return

    await safe_send_message(target, "ANSWER", {"sdp": sdp})


async def handle_ice_candidate(conn: Connection, message: Message) -> None:
    target = await get_relay_target(conn, {"creator", "joiner"})
    if target is None:
        return
    if "candidate" not in message.payload:
        await send_error(conn.websocket, "BAD_MESSAGE", "candidate is missing")
        return

    candidate = message.payload["candidate"]
    if not (candidate is None or isinstance(candidate, dict)):
        await send_error(conn.websocket, "BAD_MESSAGE", "not a valid ice candidate")
        return

    await safe_send_message(target, "ICE_CANDIDATE", {"candidate": candidate})


async def handle_leave_session(conn: Connection, message: Message) -> None:
    if conn.session is None:
        await send_error(conn.websocket, "NOT_ALLOWED", "session is already closed")
        return

    await close_session(conn.session, conn.role, REASON_LEFT)
    conn.session = None
    conn.role = None


HANDLERS = {
    "CREATE_SESSION": handle_create_session,
    "JOIN_SESSION": handle_join_session,
    "JOIN_RESPONSE": handle_join_response,
    "OFFER": handle_offer,
    "ANSWER": handle_answer,
    "ICE_CANDIDATE": handle_ice_candidate,
    "LEAVE_SESSION": handle_leave_session,
}
