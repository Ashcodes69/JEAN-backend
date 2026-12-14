import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.core.config import ICE_SERVERS
from app.schemas.protocol import Message
from app.services.sessions import (
    PAIRING_TIMEOUT_SECONDS,
    create_session,
    delete_session,
    request_join,
    respond_to_join,
)
from app.stores.memory import sessions

router = APIRouter()


async def send_error(websocket: WebSocket, code: str, message: str) -> None:
    await websocket.send_json(
        {
            "v": 1,
            "type": "ERROR",
            "payload": {
                "code": code,
                "message": message,
            },
        }
    )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    session = None
    role = None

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

            if message.type == "CREATE_SESSION" and session is None:
                session = create_session(websocket)
                role = "creator"
                await websocket.send_json(
                    {
                        "v": 1,
                        "type": "SESSION_CREATED",
                        "payload": {
                            "sessionId": session.session_id,
                            "joinToken": session.join_token,
                            "expiresIn": PAIRING_TIMEOUT_SECONDS,
                        },
                    }
                )
            elif message.type == "CREATE_SESSION" and session is not None:
                await send_error(websocket, "NOT_ALLOWED", "session is already created")
            elif message.type == "JOIN_SESSION":
                if role is not None:
                    await send_error(
                        websocket,
                        "NOT_ALLOWED",
                        "you already assigned a role in the session",
                    )
                    continue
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
                    await send_error(
                        websocket, "BAD_MESSAGE", "you cant join this session"
                    )
                    continue

                error = request_join(session_id, join_token, websocket, device_name)
                if error is not None:
                    await send_error(websocket, error, "Wrong token")
                    continue

                session = sessions[session_id]
                role = "joiner"

                await websocket.send_json(
                    {
                        "v": 1,
                        "type": "JOIN_PENDING",
                        "payload": {
                            "code": session.code,
                        },
                    }
                )

                await session.creator.send_json(
                    {
                        "v": 1,
                        "type": "JOIN_REQUEST",
                        "payload": {
                            "code": session.code,
                            "requestId": session.request_id,
                            "deviceName": session.device_name,
                        },
                    }
                )
            elif message.type == "JOIN_RESPONSE":
                if role != "creator" or session is None:
                    await send_error(
                        websocket,
                        "NOT_ALLOWED",
                        "you are not the creator or this session is no more",
                    )
                    continue

                request_id = message.payload.get("requestId")
                accepted = message.payload.get("accepted")

                if not (isinstance(request_id, str) and isinstance(accepted, bool)):
                    await send_error(
                        websocket, "BAD_MESSAGE", "problem in request payload"
                    )
                    continue

                joiner = session.joiner

                error = respond_to_join(session, request_id, accepted)
                if error:
                    await send_error(
                        websocket, error, "unable to respond to join request"
                    )
                    continue

                if accepted:
                    await websocket.send_json(
                        {
                            "v": 1,
                            "type": "PEER_JOINED",
                            "payload": {"role": "creator", "iceServers": ICE_SERVERS},
                        }
                    )

                    await joiner.send_json(
                        {
                            "v": 1,
                            "type": "PEER_JOINED",
                            "payload": {"role": "joiner", "iceServers": ICE_SERVERS},
                        }
                    )
                else:
                    await joiner.send_json(
                        {
                            "v": 1,
                            "type": "JOIN_REJECTED",
                            "payload": {},
                        }
                    )

                    await joiner.close()
                    session = None
                    role = None

            else:
                await send_error(
                    websocket, "BAD_MESSAGE", "something unexpected accurs"
                )

    except WebSocketDisconnect:
        pass

    finally:
        if session is not None and role == "creator":
            delete_session(session_id=session.session_id)
