"""Personal to-do list (requirement 1). Private: every query is filtered by the owner."""
from __future__ import annotations

from . import ServiceError, User, clean


def list_todos(db, actor: User) -> list:
    return db.execute("SELECT * FROM todos WHERE user_id = ? ORDER BY done, id DESC", (actor.id,)).fetchall()


def add_todo(db, actor: User, text: str) -> int:
    text = clean(text, "To-do", 200)
    with db:
        return db.execute("INSERT INTO todos (user_id, text) VALUES (?, ?)", (actor.id, text)).lastrowid


def set_done(db, actor: User, todo_id: int, done: bool) -> None:
    _owned(db, actor, todo_id)
    with db:
        db.execute("UPDATE todos SET done = ? WHERE id = ?", (int(done), todo_id))


def rename_todo(db, actor: User, todo_id: int, text: str) -> None:
    _owned(db, actor, todo_id)
    text = clean(text, "To-do", 200)
    with db:
        db.execute("UPDATE todos SET text = ? WHERE id = ?", (text, todo_id))


def delete_todo(db, actor: User, todo_id: int) -> None:
    _owned(db, actor, todo_id)
    with db:
        db.execute("DELETE FROM todos WHERE id = ?", (todo_id,))


def clear_done(db, actor: User) -> int:
    with db:
        return db.execute("DELETE FROM todos WHERE user_id = ? AND done = 1", (actor.id,)).rowcount


def _owned(db, actor: User, todo_id: int) -> None:
    # "Not found" for other people's items too: don't confirm that an id exists.
    row = db.execute("SELECT 1 FROM todos WHERE id = ? AND user_id = ?", (todo_id, actor.id)).fetchone()
    if row is None:
        raise ServiceError("That to-do no longer exists.")
