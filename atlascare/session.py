"""In-memory session store for conversation history"""

import threading

#Protect shared session state across concurrent requests
_LOCK = threading.Lock()
_SESSIONS: dict[str, list[dict]] = {}
MAX_TURNS = 6    #user/assistant exchanges


def get_history(session_id: str) -> list[dict]:
    """Return a copy of the stored turns for a session (oldest first)"""
    with _LOCK:
        return list(_SESSIONS.get(session_id, []))


def append_turn(session_id: str, user_message: str, assistant_message: str) -> None:
    """Append one user+assistant exchange, trimming to the last MAX_TURNS"""
    with _LOCK:
        hist = _SESSIONS.setdefault(session_id, [])
        hist.append({"role": "user", "content": user_message})
        hist.append({"role": "assistant", "content": assistant_message})
        #Keep only most recent MAX_TURNS exchanges (user + assistant)
        excess = len(hist) - 2 * MAX_TURNS
        if excess > 0:
            del hist[:excess]


def reset() -> None:
    """Clear all sessions (used by tests)"""
    with _LOCK:
        _SESSIONS.clear()
