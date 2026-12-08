"""The object every page receives: who is signed in, the database, and shared UI state."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from ..services import User


@dataclass
class AppContext:
    db: sqlite3.Connection
    user: User
    # Which team / project the insight pages are showing, shared by all tabs.
    selection: dict = field(default_factory=dict)
    # Set by the main window: navigate(category_name, page_name) jumps to a page.
    navigate: object = None
