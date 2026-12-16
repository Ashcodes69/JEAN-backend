import time
from collections import deque

MAX_CONNECTION_PER_IP = 20
MAX_SESSIONS_PER_IP = 10

SESSION_WINDOW_SECONDS = 60.0

connections_per_ip: dict[str, int] = {}
session_creations_per_ip: dict[str, deque[float]] = {}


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
    recent = session_creations_per_ip.get(ip)
    if recent is None:
        recent = deque()
        session_creations_per_ip[ip] = recent

    allowed = check_rate_limit(
        recent, limit=MAX_SESSIONS_PER_IP, window_seconds=SESSION_WINDOW_SECONDS
    )

    if not recent:
        session_creations_per_ip.pop(ip, None)
    return allowed
