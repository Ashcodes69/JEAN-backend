from fastapi import FastAPI

from app.websocket.endpoint import router as websocket_router

app = FastAPI()


@app.get("/health")
async def health():
    return {"status": "ok"}


app.include_router(websocket_router)
