"""
People, teams and projects - and the rules about who can see what.

Visibility (requirements 8 and 9):
  * Managers see every team and project.
  * Team leaders see the teams they lead (plus any they're a member of), and
    analytics ONLY for the teams they lead.
  * Employees see the teams they're a member of, and no analytics.

Design assumption (left open by the spec): only managers create and change
projects and teams, and choose team leaders.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from ..config import PROJECT_STATUS_LABEL
from . import PermissionDenied, ServiceError, User, clean


# =============================================================================
# Permission helpers
# =============================================================================
def require_manager(actor: User) -> None:
    if not actor.is_manager:
        raise PermissionDenied("Only managers can do that.")


def led_team_ids(db: sqlite3.Connection, user_id: int) -> set:
    return {r[0] for r in db.execute("SELECT id FROM teams WHERE leader_id = ?", (user_id,))}


def member_team_ids(db: sqlite3.Connection, user_id: int) -> set:
    return {r[0] for r in db.execute("SELECT team_id FROM team_members WHERE user_id = ?", (user_id,))}


def can_see_team(db, actor: User, team_id: int) -> bool:
    """May open this team's task board."""
    return (actor.is_manager or team_id in led_team_ids(db, actor.id)
            or team_id in member_team_ids(db, actor.id))


def can_manage_team(db, actor: User, team_id: int) -> bool:
    """May create/assign tasks and see analytics for this team."""
    return actor.is_manager or team_id in led_team_ids(db, actor.id)


def require_see_team(db, actor: User, team_id: int) -> None:
    if not can_see_team(db, actor, team_id):
        raise PermissionDenied("You're not part of that team.")


def require_manage_team(db, actor: User, team_id: int) -> None:
    if not can_manage_team(db, actor, team_id):
        raise PermissionDenied("Only this team's leader or a manager can do that.")


# =============================================================================
# People
# =============================================================================
def all_users(db: sqlite3.Connection) -> list[User]:
    return [User.from_row(r) for r in db.execute("SELECT * FROM users ORDER BY name")]


def get_user(db: sqlite3.Connection, user_id: int) -> User:
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise ServiceError("That person no longer exists.")
    return User.from_row(row)


def team_members(db: sqlite3.Connection, team_id: int) -> list[User]:
    rows = db.execute(
        """SELECT u.* FROM users u JOIN team_members m ON m.user_id = u.id
           WHERE m.team_id = ? ORDER BY u.name""", (team_id,))
    return [User.from_row(r) for r in rows]


# =============================================================================
# Teams
# =============================================================================
_TEAM_SELECT = """
    SELECT t.*, u.name AS leader_name,
           (SELECT COUNT(*) FROM team_members m WHERE m.team_id = t.id) AS member_count
    FROM teams t LEFT JOIN users u ON u.id = t.leader_id
"""


def all_teams(db: sqlite3.Connection) -> list:
    return db.execute(_TEAM_SELECT + " ORDER BY t.name").fetchall()


def get_team(db: sqlite3.Connection, team_id: int):
    row = db.execute(_TEAM_SELECT + " WHERE t.id = ?", (team_id,)).fetchone()
    if row is None:
        raise ServiceError("That team no longer exists.")
    return row


def visible_teams(db: sqlite3.Connection, actor: User) -> list:
    """Teams whose task boards this person can open."""
    if actor.is_manager:
        return all_teams(db)
    ids = led_team_ids(db, actor.id) | member_team_ids(db, actor.id)
    return [t for t in all_teams(db) if t["id"] in ids]


def insight_teams(db: sqlite3.Connection, actor: User) -> list:
    """Teams this person may see analytics for: all (manager) or the ones they lead."""
    if actor.is_manager:
        return all_teams(db)
    ids = led_team_ids(db, actor.id)
    return [t for t in all_teams(db) if t["id"] in ids]


def _check_people(db, ids) -> list:
    ids = sorted(set(ids))
    if ids:
        found = db.execute(f"SELECT COUNT(*) FROM users WHERE id IN ({','.join('?' * len(ids))})", ids).fetchone()[0]
        if found != len(ids):
            raise ServiceError("Some of the chosen people no longer exist.")
    return ids


def create_team(db, actor: User, name: str, description: str = "",
                leader_id: int | None = None, member_ids=()) -> int:
    require_manager(actor)
    name = clean(name, "Team name", 60)
    description = clean(description, "Description", 500, required=False)
    member_ids = _check_people(db, member_ids)
    try:
        with db:
            cur = db.execute("INSERT INTO teams (name, description) VALUES (?, ?)", (name, description))
            team_id = cur.lastrowid
            db.executemany("INSERT INTO team_members (team_id, user_id) VALUES (?, ?)",
                           [(team_id, uid) for uid in member_ids])
    except sqlite3.IntegrityError:
        raise ServiceError(f'A team called "{name}" already exists.') from None
    if leader_id is not None:
        set_team_leader(db, actor, team_id, leader_id)
    return team_id


def update_team(db, actor: User, team_id: int, name: str, description: str, member_ids) -> None:
    require_manager(actor)
    team = get_team(db, team_id)
    name = clean(name, "Team name", 60)
    description = clean(description, "Description", 500, required=False)
    member_ids = set(_check_people(db, member_ids))
    if team["leader_id"] is not None:
        member_ids.add(team["leader_id"])  # the leader is always part of their team
    try:
        with db:
            db.execute("UPDATE teams SET name = ?, description = ? WHERE id = ?", (name, description, team_id))
            db.execute("DELETE FROM team_members WHERE team_id = ?", (team_id,))
            db.executemany("INSERT INTO team_members (team_id, user_id) VALUES (?, ?)",
                           [(team_id, uid) for uid in member_ids])
            # People who left the team can't keep its open tasks: put them back in the pool.
            # (Careful: `x NOT IN (NULL)` is never true in SQL, so an empty list needs its own query.)
            sql = "UPDATE tasks SET assignee_id = NULL, status = 'todo' WHERE team_id = ? AND status != 'done'"
            if member_ids:
                sql += f" AND assignee_id NOT IN ({','.join('?' * len(member_ids))})"
            db.execute(sql, (team_id, *member_ids))
    except sqlite3.IntegrityError:
        raise ServiceError(f'A team called "{name}" already exists.') from None


def delete_team(db, actor: User, team_id: int) -> None:
    require_manager(actor)
    leader_id = get_team(db, team_id)["leader_id"]
    with db:
        db.execute("DELETE FROM teams WHERE id = ?", (team_id,))  # CASCADE removes members, links, tasks
    if leader_id is not None:
        _sync_leader_role(db, leader_id)


def set_team_leader(db, actor: User, team_id: int, leader_id: int | None) -> None:
    """Make someone the leader of a team (or None for no leader).

    Their role follows automatically: an employee who now leads a team becomes a
    team leader; a team leader who no longer leads any team goes back to employee.
    """
    require_manager(actor)
    old = get_team(db, team_id)["leader_id"]
    if leader_id is not None:
        get_user(db, leader_id)
    with db:
        db.execute("UPDATE teams SET leader_id = ? WHERE id = ?", (leader_id, team_id))
        if leader_id is not None:
            db.execute("INSERT OR IGNORE INTO team_members (team_id, user_id) VALUES (?, ?)", (team_id, leader_id))
    for uid in {old, leader_id} - {None}:
        _sync_leader_role(db, uid)


def _sync_leader_role(db, user_id: int) -> None:
    user = get_user(db, user_id)
    if user.is_manager:
        return  # managers keep their role whatever they lead
    leads = bool(led_team_ids(db, user_id))
    role = "team_leader" if leads else "employee"
    if role != user.role:
        with db:
            db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))


# =============================================================================
# Projects
# =============================================================================
_PROJECT_SELECT = """
    SELECT p.*,
           (SELECT COUNT(*) FROM project_teams pt WHERE pt.project_id = p.id) AS team_count
    FROM projects p
"""


def visible_projects(db: sqlite3.Connection, actor: User) -> list:
    if actor.is_manager:
        return db.execute(_PROJECT_SELECT + " ORDER BY p.name").fetchall()
    team_ids = led_team_ids(db, actor.id) | member_team_ids(db, actor.id)
    if not team_ids:
        return []
    marks = ",".join("?" * len(team_ids))
    return db.execute(
        _PROJECT_SELECT + f""" WHERE p.id IN (SELECT project_id FROM project_teams WHERE team_id IN ({marks}))
        ORDER BY p.name""", tuple(team_ids)).fetchall()


def get_project(db: sqlite3.Connection, project_id: int):
    row = db.execute(_PROJECT_SELECT + " WHERE p.id = ?", (project_id,)).fetchone()
    if row is None:
        raise ServiceError("That project no longer exists.")
    return row


def _check_dates(start: str | None, due: str | None):
    try:
        s = date.fromisoformat(start) if start else None
        d = date.fromisoformat(due) if due else None
    except ValueError:
        raise ServiceError("Dates must look like 2026-12-31.") from None
    if s and d and d < s:
        raise ServiceError("The due date can't be before the start date.")
    return start or None, due or None


def save_project(db, actor: User, project_id: int | None, name: str, description: str,
                 status: str, start_date: str | None, due_date: str | None) -> int:
    """Create (project_id=None) or update a project. Returns its id."""
    require_manager(actor)
    name = clean(name, "Project name", 80)
    description = clean(description, "Description", 1000, required=False)
    if status not in PROJECT_STATUS_LABEL:
        raise ServiceError("Unknown project status.")
    start_date, due_date = _check_dates(start_date, due_date)
    try:
        with db:
            if project_id is None:
                cur = db.execute(
                    "INSERT INTO projects (name, description, status, start_date, due_date) VALUES (?, ?, ?, ?, ?)",
                    (name, description, status, start_date, due_date))
                return cur.lastrowid
            db.execute("""UPDATE projects SET name = ?, description = ?, status = ?, start_date = ?, due_date = ?
                          WHERE id = ?""", (name, description, status, start_date, due_date, project_id))
            return project_id
    except sqlite3.IntegrityError:
        raise ServiceError(f'A project called "{name}" already exists.') from None


def delete_project(db, actor: User, project_id: int) -> None:
    require_manager(actor)
    with db:
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))


def project_teams(db: sqlite3.Connection, project_id: int) -> list:
    return db.execute(
        _TEAM_SELECT + " JOIN project_teams pt ON pt.team_id = t.id WHERE pt.project_id = ? ORDER BY t.name",
        (project_id,)).fetchall()


def team_projects(db: sqlite3.Connection, team_id: int) -> list:
    return db.execute(
        _PROJECT_SELECT + " JOIN project_teams pt ON pt.project_id = p.id WHERE pt.team_id = ? ORDER BY p.name",
        (team_id,)).fetchall()


def set_project_teams(db, actor: User, project_id: int, team_ids) -> None:
    """Allocate exactly these teams to a project. A team taken off the project keeps
    its finished tasks for the record, but its unfinished ones are removed."""
    require_manager(actor)
    get_project(db, project_id)
    team_ids = set(team_ids)
    with db:
        db.execute("DELETE FROM project_teams WHERE project_id = ?", (project_id,))
        db.executemany("INSERT INTO project_teams (project_id, team_id) VALUES (?, ?)",
                       [(project_id, t) for t in team_ids])
        sql = "DELETE FROM tasks WHERE project_id = ? AND status != 'done'"
        if team_ids:
            sql += f" AND team_id NOT IN ({','.join('?' * len(team_ids))})"
        db.execute(sql, (project_id, *team_ids))
