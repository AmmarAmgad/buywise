"""Conversations kept in memory. They end when the server restarts."""

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field

from app.models import UserProfile

MAX_SESSIONS = 200


@dataclass
class Session:
    session_id: str
    profile: UserProfile = field(default_factory=UserProfile)
    history: list[tuple[str, str]] = field(default_factory=list)
    # The laptop we last said to buy.
    recommended: str | None = None
    # Held while an answer is being prepared, so two requests can't mix.
    busy: threading.Lock = field(default_factory=threading.Lock)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def create(self) -> Session:
        session = Session(uuid.uuid4().hex)
        with self._lock:
            self._sessions[session.session_id] = session
            while len(self._sessions) > MAX_SESSIONS:
                self._sessions.popitem(last=False)
        return session

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            return self._sessions.get(session_id)
