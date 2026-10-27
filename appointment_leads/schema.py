from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional


@dataclass
class Message:
    """Common, source-agnostic message schema every adapter produces."""
    source: str             # gmail | outlook | instagram | messenger | whatsapp | discord | imessage
    source_message_id: str
    thread_id: str
    sender_name: str
    sender_handle: str      # email, E.164 phone, or platform-scoped user id
    received_at: str        # ISO 8601 with UTC offset, America/Toronto
    text: str
    subject: Optional[str] = None
    is_group: bool = False
    meta: dict[str, Any] = field(default_factory=dict)  # filled by context enrichment

    def to_dict(self) -> dict:
        return asdict(self)


def field_value(value: Any, status: str, how: str = "") -> dict:
    """Every extracted field carries a status: clear | inferred | unknown (+ how it was inferred)."""
    assert status in ("clear", "inferred", "unknown")
    return {"value": value, "status": status, "how": how}
