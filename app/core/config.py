import os

ICE_SERVERS = [{"urls": "stun:stun.l.google.com:19302"}]

ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
}

MAX_MESSAGE_BYTES = 65_536

