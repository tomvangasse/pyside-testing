"""
The service layer: every read and write the app does goes through here.

The UI never runs SQL itself. Pages call functions like
`tasks.create_task(db, actor, ...)`, and those functions:
  1. check the *actor* (the signed-in user) is allowed to do it,
  2. validate the input,
  3. run the SQL.

Why bother? Hiding a button is not security - if the permission check lived only
in the UI, any other route to the data (a new page, a bug, a script) would skip
it. Putting checks here means every caller gets them, and they can be unit
tested without opening a single window (see tests/).
"""
from __future__ import annotations

from dataclasses import dataclass


class ServiceError(Exception):
    """Something the user did wrong. The message is safe to show them."""


class PermissionDenied(ServiceError):
    pass


@dataclass(frozen=True)
class User:
    id: int
    email: str
    name: str
    role: str  # "employee" | "team_leader" | "manager"

    @property
    def is_manager(self) -> bool:
        return self.role == "manager"

    @property
    def is_leader(self) -> bool:
        return self.role == "team_leader"

    @property
    def initials(self) -> str:
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    @classmethod
    def from_row(cls, row) -> "User":
        return cls(row["id"], row["email"], row["name"], row["role"])


def clean(text: str, field: str, max_len: int = 200, required: bool = True) -> str:
    """Trim whitespace and check length. Shared by every service that takes text input."""
    text = (text or "").strip()
    if required and not text:
        raise ServiceError(f"{field} can't be empty.")
    if len(text) > max_len:
        raise ServiceError(f"{field} must be {max_len} characters or fewer.")
    return text
