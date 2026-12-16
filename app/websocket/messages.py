import asyncio

from fastapi import WebSocket


async def send_message(websocket: WebSocket, msg_type: str, payload: dict) -> None:
    await websocket.send_json({"v": 1, "type": msg_type, "payload": payload})


async def send_error(websocket: WebSocket, code: str, message: str) -> None:
    await send_message(websocket, "ERROR", {"code": code, "message": message})


async def safe_send_message(websocket: WebSocket, msg_type: str, payload: dict) -> bool:
    try:
        await asyncio.wait_for(
            await send_message(websocket, msg_type, payload), timeout=5
        )
        return True
    except Exception:  # noqa: BLE001
        # the peer's socket may already be closed or broken,
        # and a failed send to the other device
        # must never crash the session closer or current handler
        return False
