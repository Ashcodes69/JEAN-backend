import os

ICE_SERVERS = [{"urls": "stun:stun.l.google.com:19302"}]

ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
}

MAX_MESSAGE_BYTES = 65_536

MAX_CONNECTION_PER_IP = 20
MAX_SESSIONS_PER_IP = 10

SESSION_WINDOW_SECONDS = 60.0

