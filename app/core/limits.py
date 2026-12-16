import time
from collections import deque

from app.core.config import (
    MAX_CONNECTION_PER_IP,
    MAX_SESSIONS_PER_IP,
    SESSION_WINDOW_SECONDS,
)

connections_per_ip: dict[str, int] = {}
session_creations_per_ip: dict[str, deque[float]] = {}

_session_check_count = 0


def check_rate_limit(
    recent: deque[float], limit: int = 100, window_seconds: float = 10.0
) -> bool:
    now = time.monotonic()

    while recent and now - recent[0] > window_seconds:
        recent.popleft()

    recent.append(now)
    return len(recent) <= limit


def can_accept_connection(ip: str) -> bool:
    return connections_per_ip.get(ip, 0) < MAX_CONNECTION_PER_IP


def register_connection(ip: str) -> None:
    connections_per_ip[ip] = connections_per_ip.get(ip, 0) + 1


def unregister_connection(ip: str) -> None:
    new_count = connections_per_ip.get(ip, 0) - 1
    if new_count <= 0:
        connections_per_ip.pop(ip, None)
    else:
        connections_per_ip[ip] = new_count


def check_session_creation_limit(ip: str) -> bool:
    global _session_check_count
    recent = session_creations_per_ip.get(ip)
    if recent is None:
        recent = deque()
        session_creations_per_ip[ip] = recent

    allowed = check_rate_limit(
        recent, limit=MAX_SESSIONS_PER_IP, window_seconds=SESSION_WINDOW_SECONDS
    )

    _session_check_count += 1
    if _session_check_count % 100 == 0:
        now = time.monotonic()
        stale_ips = [
            stale_ip
            for stale_ip, dq in session_creations_per_ip.items()
            if not dq or now - dq[-1] > SESSION_WINDOW_SECONDS
        ]
        for stale_ip in stale_ips:
            session_creations_per_ip.pop(stale_ip, None)

    return allowed
