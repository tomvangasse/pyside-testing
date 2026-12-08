"""
The three dashboards - one per role, each answering "what needs my attention?".

  Manager      company-wide project health, workload balance per team, training needs
  Team leader  their teams: workload, progress, what's overdue or unassigned
  Employee     their own tasks, to-dos and what's new
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtWidgets import QHBoxLayout

from ...services import analytics as an
from ...services import knowledge as kb
from ...services import org, todos
from ...services import tasks as task_svc
from ..widgets import (
    BuiltPage, Card, badge, button, due_text, empty, fmt_date, grid, label, pct, stat_tile, progress_bar,
    table, tile_row, workload_card,
)
from .projects import training_card
from .tasks import open_task


def greeting(name: str) -> str:
    hour = datetime.now().hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    return f"Good {part}, {name.split()[0]}"


def task_list_card(ctx, title: str, tasks: list, empty_text: str, show_who: bool = False, limit: int = 6) -> Card:
    """A compact list of tasks with due badges; each opens the task dialog."""
    card = Card(title)
    if not tasks:
        return card.add(empty(empty_text))
    for t in tasks[:limit]:
        row = QHBoxLayout()
        text = label(t["title"], plain=True)
        row.addWidget(text, 1)
        meta = f"{t['project_name']}" + (f" · {t['assignee_name'] or 'Unassigned'}" if show_who else "")
        row.addWidget(label(meta, "small", plain=True))
        row.addWidget(badge(*due_text(t["due_date"], t["status"])))
        row.addWidget(button("Open", lambda t=t: _open(card, ctx, t["id"]), "link"))
        card.add(row)
    if len(tasks) > limit:
        card.add(label(f"…and {len(tasks) - limit} more.", "small"))
    return card


def _open(parent, ctx, task_id: int) -> None:
    if open_task(parent, ctx, task_id):
        ctx.navigate("Dashboard")  # re-showing the page refreshes it


# =============================================================================
class ManagerDashboard(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Dashboard")

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        self.title_label.setText(greeting(user.name))
        self.subtitle.setText("Here's how the company's projects and teams are doing.")
        self.subtitle.show()
        everything = an.company_tasks(db, user)
        prog = an.progress_of(everything)
        d = an.delivery_of(everything)
        projects = [p for p in org.visible_projects(db, user) if p["status"] != "completed"]

        health_rows, worrying = [], 0
        for p in projects:
            pp = an.progress_of(an.project_tasks(db, user, p["id"]))
            sched = an.schedule_of(p, pp)
            res = an.project_resourcing(db, user, p["id"])
            worrying += sched.tone == "bad" or res.tone == "bad"
            marker = sched.time_pct if p["start_date"] and p["due_date"] else None
            health_rows.append([p["name"], progress_bar(pp, marker=marker, caption=False),
                                badge(sched.label, sched.tone), badge(res.label, res.tone),
                                fmt_date(p["due_date"]),
                                button("Details", lambda p=p: self._open_project(p["id"]), "link")])

        self.body.addLayout(tile_row(
            stat_tile("Live projects", str(len(projects)),
                      f"{worrying} need attention" if worrying else "All on track", "bad" if worrying else "good"),
            stat_tile("Open tasks", str(prog.open), f"{prog.overdue} overdue", "bad" if prog.overdue else "good",
                      hint_tasks=prog.overdue_tasks, tasks_title="Overdue tasks across the company"),
            stat_tile("On-time delivery", "—" if d.on_time_rate is None else pct(d.on_time_rate),
                      f"{d.on_time + d.late} tasks finished"),
            stat_tile("Unassigned work", str(prog.unassigned), "tasks waiting for someone",
                      "warn" if prog.unassigned else "good",
                      tasks=prog.unassigned_tasks, tasks_title="Tasks waiting for someone"),
        ))
        health = Card("Project health", "Green = work done. Black line = time used so far: green past the line is ahead.")
        health.add(table(["Project", "Progress", "Schedule", "Resourcing", "Due", ""], health_rows, stretch_col=1)
                   if health_rows else empty("No live projects."))
        self.body.addWidget(health)

        balance = Card("Workload balance", "How evenly work is spread inside each team.")
        for t in org.all_teams(db):
            loads = an.team_workload(db, user, t["id"])
            alloc = an.allocation_of(loads, an.team_tasks(db, user, t["id"]))
            over = sum(m.level[0] == "Overloaded" for m in loads)
            row = QHBoxLayout()
            row.addWidget(label(t["name"], plain=True), 1)
            if over:
                row.addWidget(label(f"{over} overloaded", "small"))
            row.addWidget(badge(alloc.label, alloc.tone))
            row.addWidget(button("Details", lambda t=t: self._open_team(t["id"]), "link"))
            balance.add(row)
        self.body.addLayout(grid([balance, training_card(*an.training_needs(everything), compact=True)]))

    def _open_project(self, project_id: int) -> None:
        self.ctx.selection["project"] = project_id
        self.ctx.navigate("Project insights", "Overview")

    def _open_team(self, team_id: int) -> None:
        self.ctx.selection["team"] = team_id
        self.ctx.navigate("Team insights", "Workload")


# =============================================================================
class LeaderDashboard(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Dashboard")

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        self.title_label.setText(greeting(user.name))
        teams = org.insight_teams(db, user)
        self.subtitle.setText("Your teams at a glance: " + (", ".join(t["name"] for t in teams) or "none yet") + ".")
        self.subtitle.show()
        today = date.today()
        all_tasks = [t for team in teams for t in task_svc.team_tasks(db, user, team["id"])]
        open_tasks = [t for t in all_tasks if t["status"] != "done"]
        overdue = [t for t in open_tasks if an.is_overdue(t, today)]
        unassigned = [t for t in open_tasks if t["assignee_id"] is None]
        week = (today + timedelta(days=7)).isoformat()
        due_soon = [t for t in open_tasks if t["due_date"] and today.isoformat() <= t["due_date"] <= week]

        self.body.addLayout(tile_row(
            stat_tile("Open tasks", str(len(open_tasks)), f"across {len(teams)} team(s)",
                      tasks=open_tasks, tasks_title="Open tasks in your teams"),
            stat_tile("Overdue", str(len(overdue)), "need chasing" if overdue else "nothing late",
                      "bad" if overdue else "good", tasks=overdue, tasks_title="Overdue tasks in your teams"),
            stat_tile("Unassigned", str(len(unassigned)), "waiting for someone" if unassigned else "all allocated",
                      "warn" if unassigned else "good", tasks=unassigned, tasks_title="Unassigned tasks"),
            stat_tile("Due in 7 days", str(len(due_soon)), "across your teams",
                      tasks=due_soon, tasks_title="Due in the next 7 days"),
        ))
        attention_tasks = overdue + [t for t in unassigned if t not in overdue]
        attention = task_list_card(self.ctx, "Needs attention: overdue or unassigned", attention_tasks,
                                   "Nothing overdue or unassigned.", show_who=True, limit=8)
        attention.head_actions.addWidget(
            button("Assign tasks", lambda: self.ctx.navigate("Task board", "Task assignment"), "link"))
        self.body.addWidget(attention)
        for team in teams:
            tasks = an.team_tasks(db, user, team["id"])
            prog = an.progress_of(tasks)
            loads = an.team_workload(db, user, team["id"])
            alloc = an.allocation_of(loads, tasks)
            progress = Card(f"{team['name']} — progress")
            progress.add(progress_bar(prog, height=12))
            wl = workload_card(loads, f"{team['name']} — workload")
            wl.head_actions.addWidget(badge(alloc.label, alloc.tone))
            self.body.addLayout(grid([wl, progress]))
        mine = task_svc.my_tasks(db, user)
        self.body.addWidget(task_list_card(self.ctx, "Your own tasks", mine, "Nothing assigned to you."))


# =============================================================================
class EmployeeDashboard(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Dashboard")

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        self.title_label.setText(greeting(user.name))
        self.subtitle.setText("Your work at a glance.")
        self.subtitle.show()
        today = date.today()
        mine = task_svc.my_tasks(db, user)
        finished = [t for t in task_svc.my_tasks(db, user, include_done=True)
                    if t["status"] == "done" and t["completed_at"]
                    and t["completed_at"] >= (today - timedelta(days=30)).isoformat()]
        overdue = [t for t in mine if an.is_overdue(t, today)]
        week = (today + timedelta(days=7)).isoformat()
        due_soon = [t for t in mine if t["due_date"] and t["due_date"] <= week and t not in overdue]
        points = sum(t["difficulty"] for t in mine)

        self.body.addLayout(tile_row(
            stat_tile("My open tasks", str(len(mine)), f"{points} difficulty points",
                      tasks=mine, tasks_title="My open tasks"),
            stat_tile("Due this week", str(len(due_soon)), "keep an eye on these" if due_soon else "nothing urgent",
                      "warn" if due_soon else "good", tasks=due_soon, tasks_title="Due this week"),
            stat_tile("Overdue", str(len(overdue)), "talk to your team leader" if overdue else "all on time",
                      "bad" if overdue else "good", tasks=overdue, tasks_title="Your overdue tasks"),
            stat_tile("Finished (30 days)", str(len(finished)), "nice work" if finished else "",
                      tasks=finished, tasks_title="Finished in the last 30 days"),
        ))
        up_next = task_list_card(self.ctx, "Up next", mine, "Nothing assigned. Check the task board for work to pick up.")
        up_next.head_actions.addWidget(button("All my tasks", lambda: self.ctx.navigate("My tasks"), "link"))

        todo_card = Card("My to-dos")
        todo_card.head_actions.addWidget(button("Open list", lambda: self.ctx.navigate("Todo list"), "link"))
        open_todos = [t for t in todos.list_todos(db, user) if not t["done"]]
        for t in open_todos[:5]:
            todo_card.add(label("○  " + t["text"], plain=True))
        if not open_todos:
            todo_card.add(empty("All done!"))

        free = task_svc.unassigned_tasks_for(db, user)
        pick = Card("Available to pick up", f"{len(free)} unassigned task(s) in your teams.")
        pick.head_actions.addWidget(button("Browse", lambda: self.ctx.navigate("Task board", "Task assignment"), "link"))
        for t in free[:4]:
            row = QHBoxLayout()
            row.addWidget(label(t["title"], plain=True), 1)
            row.addWidget(label(f"{t['team_name']} · difficulty {t['difficulty']}", "small", plain=True))
            pick.add(row)

        news = Card("New in the knowledge base")
        posts = []
        for topic in kb.visible_topics(db, user):
            posts += kb.topic_posts(db, user, topic["id"])
        posts.sort(key=lambda p: p["created_at"], reverse=True)
        for p in posts[:4]:
            row = QHBoxLayout()
            row.addWidget(label(p["title"], plain=True), 1)
            row.addWidget(label(f"{p['topic_name']} · {fmt_date(p['created_at'])}", "small", plain=True))
            news.add(row)
        if not posts:
            news.add(empty("No posts yet."))

        self.body.addWidget(up_next)
        self.body.addLayout(grid([todo_card, pick, news], columns=3))
