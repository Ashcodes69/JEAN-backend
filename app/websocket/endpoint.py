import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.protocol import Message
from app.services.sessions import create_session, delete_session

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
                await websocket.send_json(
                    {
                        "v": 1,
                        "type": "SESSION_CREATED",
                        "payload": {
                            "sessionId": session.session_id,
                            "joinToken": session.join_token,
                            "expiresIn": 120,
                        },
                    }
                )
            elif message.type == "CREATE_SESSION" and session is not None:
                await send_error(websocket, "NOT_ALLOWED", "session is already created")
            else:
                await send_error(
                    websocket, "BAD_MESSAGE", "something unexpected accurs"
                )

    except WebSocketDisconnect:
        pass

    finally:
        if session is not None:
            delete_session(session_id=session.session_id)
