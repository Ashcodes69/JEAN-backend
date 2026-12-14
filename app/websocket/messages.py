from fastapi import WebSocket


async def send_message(websocket: WebSocket, msg_type: str, payload: dict) -> None:
    await websocket.send_json({"v": 1, "type": msg_type, "payload": payload})


async def send_error(websocket: WebSocket, code: str, message: str) -> None:
    await send_message(websocket, "ERROR", {"code": code, "message": message})
