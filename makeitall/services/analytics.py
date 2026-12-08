"""
Dashboard analytics (requirements 10-15) and data protection (requirement 26).

Every metric is computed from the tasks table. The definitions are written down here
so the team can explain (and argue about) them in the report:

  PROGRESS     share of difficulty points that are done. Points, not task count:
               finishing ten trivial tasks shouldn't look like finishing ten hard ones.
  SCHEDULE     progress compared with the share of the project's time that has passed.
  WORKLOAD     open points assigned to a person, divided by POINTS_PER_PERSON_WEEK
               = "weeks of work queued". Weighted by difficulty as requirement 11 asks.
  ALLOCATION   how evenly open work is spread across a team: the coefficient of
               variation (standard deviation / mean) of members' open points, plus
               how much work is still unassigned.
  RESOURCING   weeks the remaining work would take with the people allocated, vs
               weeks left until the due date (requirement 14).
  DELIVERY     finished tasks done on time vs late, plus open tasks already overdue.
  TRAINING     per skill area, the share of tasks delivered late or currently
               overdue. Areas that struggle repeatedly suggest training (req. 15).

Data protection (requirement 26):
  * Only managers and the team's own leader can call these (checked below).
  * Workload lists are sorted by NAME, never by score: the aim is balancing work,
    not producing a league table of individuals.
  * Training needs are reported per skill AREA, never per person, and areas with
    fewer than MIN_GROUP_SIZE tasks are hidden, because a "group" of one or two
    tasks would effectively identify the individual who did them.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date

from ..config import MIN_GROUP_SIZE, POINTS_PER_PERSON_WEEK, TASK_STATUSES
from . import User
from .tasks import _ORDER, _TASK_SELECT
from .org import get_project, require_manage_team, require_manager, team_members, project_teams


def _today(today: date | None) -> date:
    return today or date.today()


def _tasks(db, team_id: int | None = None, project_id: int | None = None) -> list:
    # Same shape as services.tasks rows (with project/team/assignee names), so the
    # UI can show any task list that comes out of here - e.g. "which 2 are overdue?"
    sql, args = _TASK_SELECT + " WHERE 1 = 1", []
    if team_id is not None:
        sql += " AND t.team_id = ?"
        args.append(team_id)
    if project_id is not None:
        sql += " AND t.project_id = ?"
        args.append(project_id)
    return db.execute(sql + _ORDER, args).fetchall()


def is_overdue(task, today: date) -> bool:
    return (task["status"] != "done" and task["due_date"] is not None
            and date.fromisoformat(task["due_date"]) < today)


# =============================================================================
# Progress
# =============================================================================
@dataclass
class Progress:
    total: int = 0
    done: int = 0
    points_total: int = 0
    points_done: int = 0
    overdue: int = 0
    unassigned: int = 0
    by_status: dict = field(default_factory=dict)  # status -> task count
    # The tasks behind the numbers above, so a count on screen can be clicked to
    # see WHICH tasks it means.
    overdue_tasks: list = field(default_factory=list)
    unassigned_tasks: list = field(default_factory=list)

    @property
    def open(self) -> int:
        return self.total - self.done

    @property
    def open_points(self) -> int:
        return self.points_total - self.points_done

    @property
    def pct(self) -> float:
        return self.points_done / self.points_total if self.points_total else 0.0


def progress_of(tasks, today: date | None = None) -> Progress:
    today = _today(today)
    p = Progress(by_status={key: 0 for key, _ in TASK_STATUSES})
    for t in tasks:
        p.total += 1
        p.points_total += t["difficulty"]
        p.by_status[t["status"]] += 1
        if t["status"] == "done":
            p.done += 1
            p.points_done += t["difficulty"]
        else:
            if is_overdue(t, today):
                p.overdue_tasks.append(t)
            if t["assignee_id"] is None:
                p.unassigned_tasks.append(t)
    p.overdue, p.unassigned = len(p.overdue_tasks), len(p.unassigned_tasks)
    return p


@dataclass
class Schedule:
    label: str          # "Ahead", "On track", "Behind", "Overdue", "Complete", "No dates"
    tone: str           # "good" | "warn" | "bad" | "neutral"
    time_pct: float     # share of the project's time already used (0-1)


def schedule_of(project, prog: Progress, today: date | None = None) -> Schedule:
    today = _today(today)
    if prog.total and prog.done == prog.total:
        return Schedule("Complete", "good", 1.0)
    if not (project["start_date"] and project["due_date"]):
        return Schedule("No dates", "neutral", 0.0)
    start, due = date.fromisoformat(project["start_date"]), date.fromisoformat(project["due_date"])
    span = max(1, (due - start).days)
    time_pct = min(1.0, max(0.0, (today - start).days / span))
    if today > due:
        return Schedule("Overdue", "bad", 1.0)
    gap = prog.pct - time_pct
    if gap >= 0.10:
        return Schedule("Ahead", "good", time_pct)
    if gap >= -0.10:
        return Schedule("On track", "good", time_pct)
    if gap >= -0.25:
        return Schedule("Slightly behind", "warn", time_pct)
    return Schedule("Behind", "bad", time_pct)


# =============================================================================
# Workload and allocation
# =============================================================================
@dataclass
class MemberLoad:
    user: User
    open_tasks: int = 0
    open_points: int = 0
    in_progress: int = 0
    overdue: int = 0

    @property
    def weeks(self) -> float:
        return self.open_points / POINTS_PER_PERSON_WEEK

    @property
    def level(self) -> tuple:
        """(label, tone) for a badge."""
        if self.weeks > 1.5:
            return "Overloaded", "bad"
        if self.weeks > 1.0:
            return "Busy", "warn"
        if self.weeks < 0.25:
            return "Free", "neutral"
        return "Balanced", "good"


def team_workload(db, actor: User, team_id: int, project_id: int | None = None,
                  today: date | None = None) -> list[MemberLoad]:
    """Open work per team member, sorted by NAME (see module docstring)."""
    require_manage_team(db, actor, team_id)
    today = _today(today)
    loads = {u.id: MemberLoad(u) for u in team_members(db, team_id)}
    for t in _tasks(db, team_id=team_id, project_id=project_id):
        load = loads.get(t["assignee_id"])
        if load is None or t["status"] == "done":
            continue
        load.open_tasks += 1
        load.open_points += t["difficulty"]
        load.in_progress += t["status"] == "in_progress"
        load.overdue += is_overdue(t, today)
    return sorted(loads.values(), key=lambda m: m.user.name)


@dataclass
class Allocation:
    label: str
    tone: str
    spread: float          # coefficient of variation of open points (0 = perfectly even)
    unassigned_tasks: int
    unassigned_points: int
    explanation: str


def allocation_of(loads: list[MemberLoad], tasks) -> Allocation:
    unassigned = [t for t in tasks if t["status"] != "done" and t["assignee_id"] is None]
    u_tasks, u_points = len(unassigned), sum(t["difficulty"] for t in unassigned)
    points = [m.open_points for m in loads]
    if not points or sum(points) == 0:
        if u_tasks:
            return Allocation("Not allocated", "bad", 0.0, u_tasks, u_points,
                              "There is open work but none of it is assigned yet.")
        return Allocation("No open work", "neutral", 0.0, 0, 0, "Nothing is waiting to be done.")
    mean = statistics.mean(points)
    cv = statistics.pstdev(points) / mean if mean else 0.0
    if cv < 0.35:
        label, tone = "Balanced", "good"
    elif cv < 0.7:
        label, tone = "Slightly uneven", "warn"
    else:
        label, tone = "Uneven", "bad"
    if u_points > sum(points) * 0.5:  # more than a third of all open work is unassigned
        label, tone = "Mostly unassigned", "warn"
    busiest, quietest = max(points), min(points)
    explanation = (f"Open work per person ranges from {quietest} to {busiest} points "
                   f"(variation {cv:.2f}; under 0.35 counts as balanced).")
    if u_tasks:
        explanation += f" {u_tasks} task(s) worth {u_points} points are not assigned yet."
    return Allocation(label, tone, cv, u_tasks, u_points, explanation)


# =============================================================================
# Resourcing
# =============================================================================
@dataclass
class Resourcing:
    people: float            # full-time equivalents (see project_resourcing)
    capacity: int            # points per week the allocated people can finish
    open_points: int
    weeks_needed: float      # at full capacity
    weeks_left: float | None  # None = no due date
    label: str
    tone: str
    explanation: str


def _resourcing(people: float, open_points: int, due: str | None, today: date) -> Resourcing:
    capacity = people * POINTS_PER_PERSON_WEEK
    weeks_needed = open_points / capacity if capacity else float("inf")
    weeks_left = None
    if due:
        weeks_left = max(0.0, (date.fromisoformat(due) - today).days / 7)
    if open_points == 0:
        return Resourcing(people, capacity, 0, 0.0, weeks_left, "No open work", "neutral",
                          "There's nothing left to do.")
    if people == 0:
        return Resourcing(people, 0, open_points, weeks_needed, weeks_left, "No people", "bad",
                          "Nobody is allocated to do the remaining work.")
    need = f"{open_points} open points ÷ ({people:g} people × {POINTS_PER_PERSON_WEEK} pts/week) = {weeks_needed:.1f} weeks of work"
    if weeks_left is None:
        return Resourcing(people, capacity, open_points, weeks_needed, None, "No deadline", "neutral",
                          need + ". Set a due date to compare against.")
    # People rarely spend 100% of their week on one project: want ~25% headroom.
    if weeks_needed <= weeks_left * 0.75:
        label, tone = "Well resourced", "good"
    elif weeks_needed <= weeks_left:
        label, tone = "Tight", "warn"
    else:
        label, tone = "Under-resourced", "bad"
    return Resourcing(people, capacity, open_points, weeks_needed, weeks_left, label, tone,
                      f"{need}, with {weeks_left:.1f} weeks until the due date.")


def project_resourcing(db, actor: User, project_id: int, today: date | None = None) -> Resourcing:
    """People are shared between projects, so each person counts as a FRACTION:
    1 / (number of unfinished projects their teams are on). Someone whose team is on
    two live projects contributes half a person to each."""
    require_manager(actor)
    project = get_project(db, project_id)
    people = {u.id for team in project_teams(db, project_id) for u in team_members(db, team["id"])}
    fte = 0.0
    for uid in people:
        live = db.execute(
            """SELECT COUNT(DISTINCT p.id) FROM projects p
               JOIN project_teams pt ON pt.project_id = p.id
               JOIN team_members m ON m.team_id = pt.team_id
               WHERE m.user_id = ? AND p.status != 'completed'""", (uid,)).fetchone()[0]
        fte += 1 / max(1, live)
    prog = progress_of(_tasks(db, project_id=project_id), today)
    return _resourcing(round(fte, 1), prog.open_points, project["due_date"], _today(today))


def team_resourcing(db, actor: User, team_id: int, today: date | None = None) -> Resourcing:
    """A team has no single deadline, so this compares queued work against the
    nearest due date of its open tasks."""
    require_manage_team(db, actor, team_id)
    tasks = [t for t in _tasks(db, team_id=team_id) if t["status"] != "done"]
    dues = sorted(t["due_date"] for t in tasks if t["due_date"])
    latest = dues[-1] if dues else None
    return _resourcing(len(team_members(db, team_id)), sum(t["difficulty"] for t in tasks), latest, _today(today))


# =============================================================================
# Delivery and training needs
# =============================================================================
@dataclass
class Delivery:
    on_time: int = 0
    late: int = 0
    overdue: int = 0      # open and past due
    upcoming: int = 0     # open, not yet due (or no due date)
    late_tasks: list = field(default_factory=list)
    overdue_tasks: list = field(default_factory=list)

    @property
    def on_time_rate(self) -> float | None:
        finished = self.on_time + self.late
        return self.on_time / finished if finished else None


def delivery_of(tasks, today: date | None = None) -> Delivery:
    today = _today(today)
    d = Delivery()
    for t in tasks:
        if t["status"] == "done":
            late = t["due_date"] and t["completed_at"] and t["completed_at"] > t["due_date"]
            if late:
                d.late += 1
                d.late_tasks.append(t)
            else:
                d.on_time += 1
        elif is_overdue(t, today):
            d.overdue += 1
            d.overdue_tasks.append(t)
        else:
            d.upcoming += 1
    return d


@dataclass
class AreaStat:
    area: str
    tasks: int
    late: int
    overdue: int
    avg_difficulty: float
    flagged: bool

    @property
    def problem_rate(self) -> float:
        return (self.late + self.overdue) / self.tasks if self.tasks else 0.0


def training_needs(tasks, today: date | None = None) -> tuple:
    """Returns (list[AreaStat] sorted worst first, number of areas hidden for privacy)."""
    today = _today(today)
    groups: dict = {}
    for t in tasks:
        groups.setdefault(t["area"], []).append(t)
    stats, hidden = [], 0
    for area, group in groups.items():
        if len(group) < MIN_GROUP_SIZE:
            hidden += 1
            continue
        d = delivery_of(group, today)
        problems = d.late + d.overdue
        # Only count tasks that had the chance to be late (finished, or past due).
        judged = d.on_time + d.late + d.overdue
        flagged = problems >= 2 and judged and problems / judged >= 0.3
        stats.append(AreaStat(area, len(group), d.late, d.overdue,
                              statistics.mean(t["difficulty"] for t in group), bool(flagged)))
    stats.sort(key=lambda s: (-s.flagged, -s.problem_rate, s.area))
    return stats, hidden


# =============================================================================
# Convenience bundles used by the pages
# =============================================================================
def project_tasks(db, actor: User, project_id: int) -> list:
    require_manager(actor)
    return _tasks(db, project_id=project_id)


def team_tasks(db, actor: User, team_id: int) -> list:
    require_manage_team(db, actor, team_id)
    return _tasks(db, team_id=team_id)


def company_tasks(db, actor: User) -> list:
    require_manager(actor)
    return _tasks(db)
