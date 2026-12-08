"""
Project tasks (requirements 2-5).

Who may do what:
  * Team leaders (for teams they lead) and managers: create, edit, delete,
    assign and move any of the team's tasks.
  * Employees: move tasks assigned to them; pick up an unassigned task in one
    of their teams, or hand one of theirs back.

Each task has at most one assignee - the schema has one assignee_id column.
Work for several people is split into several tasks (requirement 3).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from ..config import DIFFICULTY, STATUS_LABEL, TASK_AREAS
from . import PermissionDenied, ServiceError, User, clean
from .org import can_manage_team, require_manage_team, require_see_team

_TASK_SELECT = """
    SELECT t.*, p.name AS project_name, tm.name AS team_name, u.name AS assignee_name
    FROM tasks t
    JOIN projects p ON p.id = t.project_id
    JOIN teams tm ON tm.id = t.team_id
    LEFT JOIN users u ON u.id = t.assignee_id
"""
# Open tasks first, then by due date with "no due date" last, then newest.
_ORDER = " ORDER BY (t.status = 'done'), t.due_date IS NULL, t.due_date, t.id DESC"


def get_task(db: sqlite3.Connection, task_id: int):
    row = db.execute(_TASK_SELECT + " WHERE t.id = ?", (task_id,)).fetchone()
    if row is None:
        raise ServiceError("That task no longer exists.")
    return row


def team_tasks(db, actor: User, team_id: int, project_id: int | None = None) -> list:
    require_see_team(db, actor, team_id)
    sql, args = _TASK_SELECT + " WHERE t.team_id = ?", [team_id]
    if project_id is not None:
        sql += " AND t.project_id = ?"
        args.append(project_id)
    return db.execute(sql + _ORDER, args).fetchall()


def my_tasks(db, actor: User, include_done: bool = False) -> list:
    sql = _TASK_SELECT + " WHERE t.assignee_id = ?"
    if not include_done:
        sql += " AND t.status != 'done'"
    return db.execute(sql + _ORDER, (actor.id,)).fetchall()


def unassigned_tasks_for(db, actor: User) -> list:
    """Open, unassigned tasks in any team this person belongs to (for picking up work)."""
    return db.execute(
        _TASK_SELECT + """ WHERE t.assignee_id IS NULL AND t.status != 'done'
        AND t.team_id IN (SELECT team_id FROM team_members WHERE user_id = ?)""" + _ORDER,
        (actor.id,)).fetchall()


def known_areas(db) -> list[str]:
    used = [r[0] for r in db.execute("SELECT DISTINCT area FROM tasks ORDER BY area")]
    return sorted(set(TASK_AREAS) | set(used))


# =============================================================================
# Validation
# =============================================================================
def _check_fields(title, description, area, difficulty, due_date):
    title = clean(title, "Title", 120)
    description = clean(description, "Description", 2000, required=False)
    area = clean(area, "Area", 40)
    if difficulty not in DIFFICULTY:
        raise ServiceError("Difficulty must be between 1 and 5.")
    if due_date:
        try:
            date.fromisoformat(due_date)
        except ValueError:
            raise ServiceError("Due date must look like 2026-12-31.") from None
    return title, description, area, difficulty, due_date or None


def _check_member(db, team_id: int, user_id: int | None) -> None:
    if user_id is None:
        return
    ok = db.execute("SELECT 1 FROM team_members WHERE team_id = ? AND user_id = ?", (team_id, user_id)).fetchone()
    if not ok:
        raise ServiceError("Tasks can only be assigned to members of the task's team.")


# =============================================================================
# Writes
# =============================================================================
def create_task(db, actor: User, team_id: int, project_id: int, title: str, description: str = "",
                area: str = "General", difficulty: int = 3, due_date: str | None = None,
                assignee_id: int | None = None) -> int:
    require_manage_team(db, actor, team_id)
    title, description, area, difficulty, due_date = _check_fields(title, description, area, difficulty, due_date)
    allocated = db.execute("SELECT 1 FROM project_teams WHERE project_id = ? AND team_id = ?",
                           (project_id, team_id)).fetchone()
    if not allocated:
        raise ServiceError("That team isn't allocated to that project.")
    _check_member(db, team_id, assignee_id)
    with db:
        cur = db.execute(
            """INSERT INTO tasks (project_id, team_id, title, description, area, difficulty,
                                  due_date, assignee_id, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (project_id, team_id, title, description, area, difficulty, due_date, assignee_id, actor.id))
    return cur.lastrowid


def update_task(db, actor: User, task_id: int, title: str, description: str, area: str,
                difficulty: int, due_date: str | None) -> None:
    task = get_task(db, task_id)
    require_manage_team(db, actor, task["team_id"])
    fields = _check_fields(title, description, area, difficulty, due_date)
    with db:
        db.execute("""UPDATE tasks SET title = ?, description = ?, area = ?, difficulty = ?, due_date = ?
                      WHERE id = ?""", (*fields, task_id))


def delete_task(db, actor: User, task_id: int) -> None:
    task = get_task(db, task_id)
    require_manage_team(db, actor, task["team_id"])
    with db:
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def assign_task(db, actor: User, task_id: int, assignee_id: int | None) -> None:
    task = get_task(db, task_id)
    if not can_manage_team(db, actor, task["team_id"]):
        # Employees may only claim an unassigned task, or give back their own.
        claiming = task["assignee_id"] is None and assignee_id == actor.id
        releasing = task["assignee_id"] == actor.id and assignee_id is None
        if not (claiming or releasing):
            raise PermissionDenied("Only the team leader can assign this task to someone else.")
    if task["status"] == "done":
        raise ServiceError("Finished tasks can't be reassigned.")
    _check_member(db, task["team_id"], assignee_id)
    with db:
        if assignee_id is None:
            # Nobody is working on it any more, so it goes back to To do.
            db.execute("UPDATE tasks SET assignee_id = NULL, status = 'todo' WHERE id = ?", (task_id,))
        else:
            db.execute("UPDATE tasks SET assignee_id = ? WHERE id = ?", (assignee_id, task_id))


def can_move(db, actor: User, task) -> bool:
    return can_manage_team(db, actor, task["team_id"]) or task["assignee_id"] == actor.id


def set_status(db, actor: User, task_id: int, status: str, today: date | None = None) -> None:
    if status not in STATUS_LABEL:
        raise ServiceError("Unknown status.")
    task = get_task(db, task_id)
    if not can_move(db, actor, task):
        raise PermissionDenied("You can only move tasks assigned to you.")
    if status != "todo" and task["assignee_id"] is None:
        raise ServiceError("Assign this task to someone before starting it.")
    completed = (today or date.today()).isoformat() if status == "done" else None
    if status == "done" and task["status"] == "done":
        completed = task["completed_at"]  # keep the original completion date
    with db:
        db.execute("UPDATE tasks SET status = ?, completed_at = ? WHERE id = ?", (status, completed, task_id))
