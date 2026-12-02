"""One place that writes the audit history, so every recorded action has the same shape."""
from ..models.db import AuditEvent


def record(sessions, action: str, subject_id: str, summary: str, detail: dict | None = None) -> None:
    with sessions.begin() as s:
        s.add(AuditEvent(action=action, subject_id=subject_id, summary=summary[:300], detail=detail))
