import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.protocol import Message
from app.websocket.connection import Connection
from app.websocket.handlers import HANDLERS
from app.websocket.lifecycle import REASON_DISCONNECTED, close_session
from app.websocket.messages import send_error

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    conn = Connection(websocket)

    try:
        while True:
            data = await websocket.receive_text()

            try:
                parsed = json.loads(data)
            except json.JSONDecodeError:
                await send_error(websocket, "BAD_MESSAGE", "Invalid JSON")
                continue

            if not isinstance(parsed, dict):
                await send_error(
                    websocket, "BAD_MESSAGE", "Message must be a JSON object"
                )
                continue

            version = parsed.get("v")
            if isinstance(version, bool) or version != 1:
                await send_error(
                    websocket,
                    "UNSUPPORTED_VERSION",
                    "Only protocol version 1 is supported",
                )
                continue

            try:
                message = Message.model_validate(parsed)
            except ValidationError:
                await send_error(
                    websocket, "BAD_MESSAGE", "Message does not match protocol schema"
                )
                continue

            conn.forget_closed_session()
            handler = HANDLERS.get(message.type)
            if handler is None:
                await send_error(websocket, "BAD_MESSAGE", "unknown message type")
            else:
                await handler(conn, message)

    except WebSocketDisconnect:
        pass

    finally:
        if conn.session is not None:
            await close_session(conn.session, conn.role, REASON_DISCONNECTED)
