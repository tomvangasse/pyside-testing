"""
Team insights (8 sections, for managers and the team's own leader) and the
manager-only Team management pages.
"""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QTextEdit

from ...config import POINTS_PER_PERSON_WEEK, ROLES
from ...services import analytics as an
from ...services import org
from ...services import tasks as task_svc
from ..navkit import proposed_pill
from ..theme import TONE
from ..widgets import (
    BuiltPage, Card, EntityPicker, PeoplePicker, Page, StackedBar, attempt, badge, button, clear_layout, combo,
    confirm, count_cell, empty, grid, label, legend, pct, stat_tile, progress_bar, table, task_link, tile_row, workload_card,
)
from .projects import resourcing_card, training_card

TITLES = {
    "overview": "Team overview",
    "people": "People",
    "leader": "Team leader",
    "resources": "Resources",
    "progress": "Progress",
    "projects": "Assigned projects",
    "delivery": "Task delivery",
    "workload": "Workload",
}


def delivery_card(d, title: str = "Task delivery") -> Card:
    items = [("On time", d.on_time, TONE["good"]), ("Late", d.late, TONE["serious"]),
             ("Overdue (open)", d.overdue, TONE["bad"]), ("Not due yet", d.upcoming, TONE["neutral"])]
    rate = "—" if d.on_time_rate is None else pct(d.on_time_rate)
    card = Card(title, f"{rate} of finished tasks were delivered on time.")
    for tasks, what, tone in ((d.late_tasks, "late", "serious"), (d.overdue_tasks, "overdue", "bad")):
        if tasks:
            card.head_actions.addWidget(task_link(f"{len(tasks)} {what}", tasks,
                                                  f"{'Finished late' if what == 'late' else 'Overdue'} tasks", tone))
    card.add(StackedBar(items))
    card.add(legend(items))
    return card


class TeamInsightPage(BuiltPage):
    def __init__(self, ctx, section: str):
        super().__init__(ctx, TITLES[section], section="Team insights")
        self.section = section
        self.picker = EntityPicker(ctx, "team", lambda: org.insight_teams(ctx.db, ctx.user))
        self.picker.picked.connect(self.refresh)
        self.actions.addWidget(self.picker)

    def build(self) -> None:
        team_id = self.picker.reload()
        if team_id is None:
            self.subtitle.hide()
            self.body.addWidget(empty("No teams to show."))
            return
        team = org.get_team(self.ctx.db, team_id)
        self.subtitle.setText(f"Led by {team['leader_name'] or 'nobody yet'} · {team['member_count']} members · "
                              f"{team['description']}")
        self.subtitle.show()
        tasks = an.team_tasks(self.ctx.db, self.ctx.user, team_id)
        getattr(self, "_" + self.section)(team, tasks)

    # ---- sections ---------------------------------------------------------------------
    def _overview(self, team, tasks):
        db, user = self.ctx.db, self.ctx.user
        prog = an.progress_of(tasks)
        loads = an.team_workload(db, user, team["id"])
        alloc = an.allocation_of(loads, tasks)
        d = an.delivery_of(tasks)
        res = an.team_resourcing(db, user, team["id"])
        projects = [p for p in org.team_projects(db, team["id"]) if p["status"] != "completed"]
        self.body.addLayout(tile_row(
            stat_tile("Open tasks", str(prog.open), f"{prog.overdue} overdue", "bad" if prog.overdue else "good",
                      hint_tasks=prog.overdue_tasks, tasks_title=f"Overdue in {team['name']}"),
            stat_tile("Work allocation", alloc.label, f"{alloc.unassigned_tasks} unassigned",
                      "warn" if alloc.unassigned_tasks else "good",
                      hint_tasks=prog.unassigned_tasks, tasks_title=f"Unassigned in {team['name']}"),
            stat_tile("On-time delivery", "—" if d.on_time_rate is None else pct(d.on_time_rate),
                      f"{d.on_time + d.late} tasks finished"),
            stat_tile("Live projects", str(len(projects)), ", ".join(p["name"] for p in projects) or "None"),
        ))
        progress = Card("Progress", "All projects together.")
        progress.add(progress_bar(prog))
        self.body.addLayout(grid([workload_card(loads), progress, delivery_card(d), resourcing_card(res)]))

    def _people(self, team, tasks):
        db, user = self.ctx.db, self.ctx.user
        rows = []
        for m in an.team_workload(db, user, team["id"]):
            role = "Leader" if m.user.id == team["leader_id"] else ROLES[m.user.role]
            done = sum(1 for t in tasks if t["assignee_id"] == m.user.id and t["status"] == "done")
            rows.append([m.user.name, m.user.email, role, m.open_tasks, m.in_progress, done])
        self.body.addWidget(Card(f"{len(rows)} members").add(
            table(["Name", "Email", "Role", "Open tasks", "In progress", "Finished"], rows)
            if rows else empty("No members yet.")))

    def _leader(self, team, tasks):
        db = self.ctx.db
        if team["leader_id"] is None:
            self.body.addWidget(empty("This team has no leader. A manager can choose one under Team management."))
            return
        leader = org.get_user(db, team["leader_id"])
        led = [t["name"] for t in org.all_teams(db) if t["leader_id"] == leader.id]
        own = task_svc.my_tasks(db, leader)
        card = Card(leader.name, leader.email)
        card.add(label(f"Role: {ROLES[leader.role]}"))
        card.add(label("Leads: " + ", ".join(led), plain=True))
        card.add(label(f"Has {len(own)} open task(s) of their own.", "small"))
        self.body.addWidget(card)
        team_card = Card("What the leader is responsible for")
        prog = an.progress_of(tasks)
        line = QHBoxLayout()
        line.setSpacing(4)
        line.addWidget(label(f"{prog.total} tasks in this team ·"))
        line.addWidget(task_link(f"{prog.unassigned} waiting to be assigned", prog.unassigned_tasks,
                                 "Waiting to be assigned", "warn", "") if prog.unassigned
                       else label("0 waiting to be assigned"))
        line.addWidget(label("·"))
        line.addWidget(task_link(f"{prog.overdue} overdue", prog.overdue_tasks, "Overdue tasks", "bad", "")
                       if prog.overdue else label("0 overdue"))
        line.addStretch(1)
        team_card.add(line)
        self.body.addWidget(team_card)

    def _resources(self, team, tasks):
        res = an.team_resourcing(self.ctx.db, self.ctx.user, team["id"])
        self.body.addLayout(tile_row(
            stat_tile("People", str(team["member_count"]), "including the leader"),
            stat_tile("Capacity per week", f"{res.capacity} pts", f"{POINTS_PER_PERSON_WEEK} pts per person"),
            stat_tile("Open work", f"{res.open_points} pts", f"{res.weeks_needed:.1f} weeks at full capacity"),
        ))
        self.body.addWidget(resourcing_card(res))
        self.body.addWidget(label("For a team, the deadline used is the latest due date among its open tasks.",
                                  "small"))

    def _progress(self, team, tasks):
        prog = an.progress_of(tasks)
        overall = Card("All projects", "Share of difficulty points done.")
        overall.add(progress_bar(prog, height=12))
        self.body.addWidget(overall)
        per_project = Card("By project")
        for p in org.team_projects(self.ctx.db, team["id"]):
            pp = an.progress_of([t for t in tasks if t["project_id"] == p["id"]])
            per_project.add(label(p["name"], "cardTitle", plain=True))
            per_project.add(progress_bar(pp))
        self.body.addWidget(per_project)

    def _projects(self, team, tasks):
        rows = []
        for p in org.team_projects(self.ctx.db, team["id"]):
            pp = an.progress_of([t for t in tasks if t["project_id"] == p["id"]])
            rows.append([p["name"], p["status"].replace("_", " ").title(), pp.open,
                         count_cell(pp.overdue_tasks, f"Overdue on {p['name']}"),
                         progress_bar(pp, caption=False)])
        self.body.addWidget(Card("Projects").add(
            table(["Project", "Status", "Open tasks", "Overdue", "Team's progress"], rows, stretch_col=4)
            if rows else empty("This team isn't on any projects.")))

    def _delivery(self, team, tasks):
        self.body.addWidget(delivery_card(an.delivery_of(tasks)))
        rows = []
        for p in org.team_projects(self.ctx.db, team["id"]):
            d = an.delivery_of([t for t in tasks if t["project_id"] == p["id"]])
            rows.append([p["name"], d.on_time, count_cell(d.late_tasks, f"Finished late on {p['name']}", "serious"),
                         count_cell(d.overdue_tasks, f"Overdue on {p['name']}"), d.upcoming,
                         "—" if d.on_time_rate is None else pct(d.on_time_rate)])
        self.body.addWidget(Card("By project").add(
            table(["Project", "On time", "Late", "Overdue", "Not due yet", "On-time rate"], rows)
            if rows else empty("No projects.")))
        self.body.addWidget(training_card(*an.training_needs(tasks)))

    def _workload(self, team, tasks):
        loads = an.team_workload(self.ctx.db, self.ctx.user, team["id"])
        alloc = an.allocation_of(loads, tasks)
        card = workload_card(loads)
        card.head_actions.addWidget(badge(alloc.label, alloc.tone))
        self.body.addWidget(card)
        self.body.addWidget(Card("Is the work balanced?").add(label(alloc.explanation, wrap=True)))
        self.body.addWidget(label("Sorted by name on purpose: this is for balancing work, not ranking people.",
                                  "small"))


# =============================================================================
# Team management (managers) - "?" pages in the design doc
# =============================================================================
def _people(db) -> list:
    """[(id, name, "Role · their teams")] for the people picker. Managers aren't team members."""
    teams_of = {}
    for t in org.all_teams(db):
        for u in org.team_members(db, t["id"]):
            teams_of.setdefault(u.id, []).append(t["name"])
    return [(u.id, u.name, " · ".join([ROLES[u.role]] + teams_of.get(u.id, ["no team"])))
            for u in org.all_users(db) if not u.is_manager]


def _leader_items(db) -> list:
    return [("No leader", None)] + [(f"{u.name}  ·  {ROLES[u.role]}", u.id) for u in org.all_users(db)]


class CreateTeamPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Create a team", "Choosing a leader makes them a team leader automatically.")
        self.title_row.insertWidget(1, proposed_pill())
        self.card = Card("New team")
        self.body.addWidget(self.card)
        self.body.addStretch(1)

    def refresh(self) -> None:
        clear_layout(self.card.body)
        db = self.ctx.db
        self.name = QLineEdit()
        self.desc = QLineEdit()
        self.leader = combo(_leader_items(db))
        self.members = PeoplePicker(_people(db))
        for text, w in [("Name", self.name), ("Description", self.desc), ("Leader", self.leader)]:
            row = QHBoxLayout()
            lbl = label(text)
            lbl.setFixedWidth(90)
            row.addWidget(lbl)
            row.addWidget(w, 1)
            self.card.add(row)
        self.card.add(label("Members", "cardTitle"))
        self.card.add(self.members)
        self.feedback = label("", "notice", wrap=True)
        self.feedback.hide()
        self.card.add(self.feedback)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Create team", self._create, "primary"))
        self.card.add(row)

    def _create(self) -> None:
        name = self.name.text().strip()
        if attempt(self, org.create_team, self.ctx.db, self.ctx.user, self.name.text(), self.desc.text(),
                   self.leader.currentData(), self.members.values()):
            self.refresh()
            self.feedback.setText(f'Created team "{name}". Allocate it to a project under Project allocation.')
            self.feedback.show()


class ModifyTeamPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Modify a team", "Rename a team and change who's in it.")
        self.title_row.insertWidget(1, proposed_pill())
        self.picker = EntityPicker(ctx, "team", lambda: org.all_teams(ctx.db))
        self.picker.picked.connect(self.refresh)
        self.actions.addWidget(self.picker)

    def build(self) -> None:
        team_id = self.picker.reload()
        if team_id is None:
            self.body.addWidget(empty("No teams yet."))
            return
        db = self.ctx.db
        team = org.get_team(db, team_id)
        card = Card(team["name"], f"Leader: {team['leader_name'] or 'none'} (change it under Assign leaders).")
        name, desc = QLineEdit(team["name"]), QTextEdit()
        desc.setAcceptRichText(False)
        desc.setPlainText(team["description"])
        desc.setFixedHeight(70)
        members = PeoplePicker(_people(db), [u.id for u in org.team_members(db, team_id)])
        for text, w in [("Name", name), ("Description", desc)]:
            row = QHBoxLayout()
            lbl = label(text)
            lbl.setFixedWidth(90)
            row.addWidget(lbl)
            row.addWidget(w, 1)
            card.add(row)
        card.add(label("Members", "cardTitle"))
        card.add(members)
        card.add(label("Removing someone puts their unfinished tasks in this team back to 'Unassigned'.", "small"))
        row = QHBoxLayout()
        row.addWidget(button("Delete team", lambda: self._delete(team), "danger"))
        row.addStretch(1)
        row.addWidget(button("Save changes", lambda: self._save(team_id, name, desc, members), "primary"))
        card.add(row)
        self.body.addWidget(card)

    def _save(self, team_id, name, desc, members) -> None:
        if attempt(self, org.update_team, self.ctx.db, self.ctx.user, team_id, name.text(), desc.toPlainText(),
                   members.values()):
            self.refresh()

    def _delete(self, team) -> None:
        if confirm(self, f'Delete "{team["name"]}"? Its tasks are deleted too. This can\'t be undone.'):
            if attempt(self, org.delete_team, self.ctx.db, self.ctx.user, team["id"]):
                self.ctx.selection.pop("team", None)
                self.refresh()


class AssignLeadersPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Assign leaders",
                         "Changes apply straight away. A new leader becomes a Team leader; someone who no longer "
                         "leads any team goes back to Employee.")
        self.title_row.insertWidget(1, proposed_pill())

    def build(self) -> None:
        db = self.ctx.db
        rows = []
        for t in org.all_teams(db):
            box = combo(_leader_items(db), t["leader_id"])
            box.setMinimumWidth(260)
            box.currentIndexChanged.connect(lambda _i, t=t, box=box: self._set(t["id"], box.currentData()))
            rows.append([t["name"], t["member_count"], box])
        self.body.addWidget(Card("Teams").add(
            table(["Team", "Members", "Leader"], rows) if rows else empty("No teams yet.")))

    def _set(self, team_id, leader_id) -> None:
        attempt(self, org.set_team_leader, self.ctx.db, self.ctx.user, team_id, leader_id)
        QTimer.singleShot(0, self.refresh)
