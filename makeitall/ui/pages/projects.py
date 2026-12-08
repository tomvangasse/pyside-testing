"""
Manager pages about projects: Project insights (6 sections) and Project allocation.

ProjectInsightPage is ONE class used for all six tabs - the `section` argument
picks which part to build. The tabs share a project picker (ctx.selection), so
switching tab keeps the same project.
"""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QTextEdit, QVBoxLayout

from ...config import PROJECT_STATUS_LABEL, PROJECT_STATUSES, POINTS_PER_PERSON_WEEK, MIN_GROUP_SIZE
from ...services import analytics as an
from ...services import org
from ..widgets import (
    BuiltPage, Card, CheckList, DateField, EntityPicker, FormDialog, LoadBar, attempt, badge, button, combo,
    confirm, due_text, empty, fmt_date, grid, label, pct, stat_tile, progress_bar, table, tile_row, workload_card,
)

TITLES = {
    "overview": "Project overview",
    "teams": "Teams on this project",
    "progress": "Progress",
    "allocation": "Allocation",
    "resources": "Resources",
    "training": "Training needs",
}


def progress_card(project, prog, sched, title: str = "Progress") -> Card:
    card = Card(title, f"{prog.done} of {prog.total} tasks done · {prog.points_done} of {prog.points_total} "
                       "difficulty points")
    row = QHBoxLayout()
    row.addWidget(label(pct(prog.pct), "statValue"))
    row.addSpacing(8)
    row.addWidget(badge(sched.label, sched.tone))
    row.addStretch(1)
    card.add(row)
    marker = sched.time_pct if project["start_date"] and project["due_date"] else None
    card.add(progress_bar(prog, height=12, marker=marker))
    if marker is not None:
        card.add(label(f"Black line = time used so far ({pct(sched.time_pct)} of "
                       f"{fmt_date(project['start_date'])} → {fmt_date(project['due_date'])}). "
                       "Green past the line = ahead of schedule.", "small", wrap=True))
    return card


def training_card(stats, hidden: int, compact: bool = False) -> Card:
    card = Card("Training needs",
                "Skill areas where work is often late or overdue. Reported per area, never per person.")
    flagged = [s for s in stats if s.flagged]
    if compact:
        if not flagged:
            card.add(label("No skill area stands out right now.", "small"))
        for s in flagged:
            row = QHBoxLayout()
            row.addWidget(label(s.area))
            row.addStretch(1)
            row.addWidget(label(f"{s.late} late · {s.overdue} overdue of {s.tasks}", "small"))
            row.addWidget(badge("Training suggested", "warn"))
            card.add(row)
    else:
        rows = [[s.area, s.tasks, s.late, s.overdue, pct(s.problem_rate), f"{s.avg_difficulty:.1f}",
                 badge("Training suggested", "warn") if s.flagged else badge("OK", "good")] for s in stats]
        card.add(table(["Skill area", "Tasks", "Finished late", "Overdue now", "Problem rate", "Avg difficulty", ""], rows)
                 if rows else empty("Not enough tasks yet to say."))
        card.add(label("Flagged when at least two tasks and 30% of tasks that are due were late or overdue.", "small"))
    if hidden:
        card.add(label(f"{hidden} skill area(s) have fewer than {MIN_GROUP_SIZE} tasks and are hidden, so "
                       "they can't point at an individual.", "small", wrap=True))
    return card


def resourcing_card(res) -> Card:
    card = Card("Resourcing", "Is there enough capacity to finish the open work in time?")
    row = QHBoxLayout()
    row.addWidget(badge(res.label, res.tone))
    row.addStretch(1)
    card.add(row)
    card.add(label(res.explanation, wrap=True))
    return card


class ProjectInsightPage(BuiltPage):
    def __init__(self, ctx, section: str):
        super().__init__(ctx, TITLES[section], section="Project insights")
        self.section = section
        self.picker = EntityPicker(ctx, "project", lambda: org.visible_projects(ctx.db, ctx.user))
        self.picker.picked.connect(self.refresh)
        self.actions.addWidget(self.picker)

    def build(self) -> None:
        project_id = self.picker.reload()
        if project_id is None:
            self.subtitle.hide()
            self.body.addWidget(empty("No projects yet. Create one under Project allocation."))
            return
        db, user = self.ctx.db, self.ctx.user
        project = org.get_project(db, project_id)
        tasks = an.project_tasks(db, user, project_id)
        prog = an.progress_of(tasks)
        sched = an.schedule_of(project, prog)
        dates = (f"{fmt_date(project['start_date'])} → {fmt_date(project['due_date'])}"
                 if project["due_date"] else "No due date")
        self.subtitle.setText(f"{PROJECT_STATUS_LABEL[project['status']]} · {dates} · {project['description']}")
        self.subtitle.show()
        getattr(self, "_" + self.section)(project, tasks, prog, sched)

    # ---- sections ------------------------------------------------------------------
    def _overview(self, project, tasks, prog, sched):
        db, user = self.ctx.db, self.ctx.user
        res = an.project_resourcing(db, user, project["id"])
        teams = org.project_teams(db, project["id"])
        self.body.addLayout(tile_row(
            stat_tile("Progress", pct(prog.pct), sched.label, sched.tone),
            stat_tile("Open tasks", str(prog.open), f"{prog.overdue} overdue", "bad" if prog.overdue else "good",
                      hint_tasks=prog.overdue_tasks, tasks_title=f"Overdue on {project['name']}"),
            stat_tile("Resourcing", f"{res.people:g} people", res.label, res.tone),
            stat_tile("Teams", str(len(teams)), f"{prog.unassigned} tasks unassigned",
                      "warn" if prog.unassigned else "good",
                      hint_tasks=prog.unassigned_tasks, tasks_title=f"Unassigned on {project['name']}"),
        ))
        alloc_card = Card("Allocation", "How evenly open work is spread inside each team.")
        for t in teams:
            loads = an.team_workload(db, user, t["id"], project["id"])
            alloc = an.allocation_of(loads, [x for x in tasks if x["team_id"] == t["id"]])
            row = QHBoxLayout()
            row.addWidget(label(t["name"], plain=True))
            row.addStretch(1)
            row.addWidget(badge(alloc.label, alloc.tone))
            alloc_card.add(row)
        if not teams:
            alloc_card.add(empty("No teams allocated yet."))
        stats, hidden = an.training_needs(tasks)
        self.body.addLayout(grid([progress_card(project, prog, sched), resourcing_card(res),
                                  alloc_card, training_card(stats, hidden, compact=True)]))

    def _teams(self, project, tasks, prog, sched):
        rows = []
        for t in org.project_teams(self.ctx.db, project["id"]):
            tp = an.progress_of([x for x in tasks if x["team_id"] == t["id"]])
            rows.append([t["name"], t["leader_name"] or "No leader", t["member_count"], tp.open,
                         f"{tp.points_done} / {tp.points_total}", progress_bar(tp, caption=False)])
        self.body.addWidget(Card("Allocated teams").add(
            table(["Team", "Leader", "Members", "Open tasks", "Points done", "Progress"], rows, stretch_col=5)
            if rows else empty("No teams allocated. Use Project allocation › Team allocation.")))

    def _progress(self, project, tasks, prog, sched):
        self.body.addWidget(progress_card(project, prog, sched))
        per_team = Card("By team")
        for t in org.project_teams(self.ctx.db, project["id"]):
            tp = an.progress_of([x for x in tasks if x["team_id"] == t["id"]])
            per_team.add(label(t["name"], "cardTitle", plain=True))
            per_team.add(progress_bar(tp))
        self.body.addWidget(per_team)
        overdue = [t for t in tasks if an.is_overdue(t, date.today())]
        self._overdue_table(overdue)

    def _overdue_table(self, overdue):
        names = {u.id: u.name for u in org.all_users(self.ctx.db)}
        rows = [[t["title"], t["area"], names.get(t["assignee_id"], "Unassigned"), t["difficulty"],
                 badge(*due_text(t["due_date"], t["status"]))] for t in overdue]
        self.body.addWidget(Card(f"Overdue tasks ({len(rows)})").add(
            table(["Task", "Area", "Assigned to", "Difficulty", "Due"], rows) if rows else empty("Nothing overdue.")))

    def _allocation(self, project, tasks, prog, sched):
        db, user = self.ctx.db, self.ctx.user
        teams = org.project_teams(db, project["id"])
        if not teams:
            self.body.addWidget(empty("No teams allocated yet."))
        for t in teams:
            loads = an.team_workload(db, user, t["id"], project["id"])
            alloc = an.allocation_of(loads, [x for x in tasks if x["team_id"] == t["id"]])
            card = workload_card(loads, f"{t['name']} — open work on this project", alloc.explanation)
            card.head_actions.addWidget(badge(alloc.label, alloc.tone))
            self.body.addWidget(card)

    def _resources(self, project, tasks, prog, sched):
        res = an.project_resourcing(self.ctx.db, self.ctx.user, project["id"])
        weeks_left = "—" if res.weeks_left is None else f"{res.weeks_left:.1f}"
        self.body.addLayout(tile_row(
            stat_tile("People (full-time equivalent)", f"{res.people:g}", "Shared people count part-time"),
            stat_tile("Capacity per week", f"{res.capacity:g} pts", f"{POINTS_PER_PERSON_WEEK} pts per person"),
            stat_tile("Open work", f"{res.open_points} pts", f"{prog.open} tasks"),
            stat_tile("Weeks needed / left", f"{res.weeks_needed:.1f} / {weeks_left}", res.label, res.tone),
        ))
        self.body.addWidget(resourcing_card(res))
        how = Card("How this is worked out")
        how.add(label(
            "Each person on an allocated team counts as 1 ÷ (number of unfinished projects their teams are on): "
            "someone whose team is on two live projects gives half their week to each. Capacity is those people × "
            f"{POINTS_PER_PERSON_WEEK} points per week. 'Well resourced' leaves at least 25% slack before the due "
            "date, 'Tight' fits with less slack, 'Under-resourced' doesn't fit.", wrap=True))
        self.body.addWidget(how)

    def _training(self, project, tasks, prog, sched):
        self.body.addWidget(training_card(*an.training_needs(tasks)))


# =============================================================================
# Project allocation
# =============================================================================
def project_dialog(parent, ctx, project=None) -> bool:
    db, user = ctx.db, ctx.user
    name = QLineEdit(project["name"] if project else "")
    desc = QTextEdit()
    desc.setAcceptRichText(False)
    desc.setPlainText(project["description"] if project else "")
    desc.setFixedHeight(80)
    status = combo([(t, k) for k, t in PROJECT_STATUSES], project["status"] if project else "planning")
    start = DateField(project["start_date"] if project else None, default_days=0)
    due = DateField(project["due_date"] if project else None, default_days=90)
    if not project:
        start.enabled.setChecked(True)
        due.enabled.setChecked(True)
    teams = CheckList([(t["name"], t["id"]) for t in org.all_teams(db)],
                      [t["id"] for t in org.project_teams(db, project["id"])] if project else ())

    def save():
        pid = org.save_project(db, user, project["id"] if project else None, name.text(), desc.toPlainText(),
                               status.currentData(), start.value(), due.value())
        if not project:
            org.set_project_teams(db, user, pid, teams.values())

    dlg = FormDialog(parent, "Edit project" if project else "New project", save)
    dlg.add("Name", name)
    dlg.add("Description", desc)
    dlg.add("Status", status)
    dlg.add("Start date", start)
    dlg.add("Due date", due)
    if not project:
        dlg.add("Teams", teams)
    return bool(dlg.exec())


class ProjectsAdminPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Projects", "Create projects and change their details, status and dates.")
        self.actions.addWidget(button("+ New project", self._new, "primary"))

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        rows = []
        for p in org.visible_projects(db, user):
            prog = an.progress_of(an.project_tasks(db, user, p["id"]))
            teams = ", ".join(t["name"] for t in org.project_teams(db, p["id"])) or "—"
            edit = button("Edit", lambda p=p: self._edit(p), "link")
            delete = button("Delete", lambda p=p: self._delete(p), "link")
            rows.append([p["name"], PROJECT_STATUS_LABEL[p["status"]], fmt_date(p["start_date"]),
                         fmt_date(p["due_date"]), teams, pct(prog.pct), edit, delete])
        self.body.addWidget(Card(f"{len(rows)} projects").add(
            table(["Project", "Status", "Start", "Due", "Teams", "Progress", "", ""], rows, stretch_col=4)
            if rows else empty("No projects yet.")))

    def _new(self) -> None:
        if project_dialog(self, self.ctx):
            self.refresh()

    def _edit(self, project) -> None:
        if project_dialog(self, self.ctx, project):
            self.refresh()

    def _delete(self, project) -> None:
        if confirm(self, f'Delete "{project["name"]}" and all of its tasks? This can\'t be undone.'):
            if attempt(self, org.delete_project, self.ctx.db, self.ctx.user, project["id"]):
                self.refresh()


def team_load(weeks: float) -> tuple:
    """(label, tone) for a whole team, same thresholds as a person's workload."""
    if weeks > 1.5:
        return "Overloaded", "bad"
    if weeks > 1.0:
        return "Busy", "warn"
    if weeks < 0.25:
        return "Lots of room", "neutral"
    return "Has room", "good"


class TeamAllocationPage(BuiltPage):
    """Two lists - teams ON the project and teams that could join - and one click
    moves a team across. Every change is saved at once and the resourcing verdict
    above recalculates, so a manager sees the effect of each decision immediately
    (no "tick boxes, then remember to press Save")."""

    def __init__(self, ctx):
        super().__init__(ctx, "Team allocation", "Choose which teams work on each project.")
        self.picker = EntityPicker(ctx, "project", lambda: org.visible_projects(ctx.db, ctx.user))
        self.picker.picked.connect(self.refresh)
        self.actions.addWidget(self.picker)

    def build(self) -> None:
        project_id = self.picker.reload()
        if project_id is None:
            self.body.addWidget(empty("No projects yet."))
            return
        db, user = self.ctx.db, self.ctx.user
        on_project = {t["id"] for t in org.project_teams(db, project_id)}
        tasks = an.project_tasks(db, user, project_id)
        res = an.project_resourcing(db, user, project_id)

        teams = []  # one dict per team with everything the rows need
        for t in org.all_teams(db):
            open_pts = sum(m.open_points for m in an.team_workload(db, user, t["id"]))
            capacity = max(1, t["member_count"]) * POINTS_PER_PERSON_WEEK
            teams.append({
                **dict(t),
                "weeks": open_pts / capacity,
                "open_here": sum(1 for k in tasks if k["team_id"] == t["id"] and k["status"] != "done"),
                "projects": [p["name"] for p in org.team_projects(db, t["id"])
                             if p["status"] != "completed" and p["id"] != project_id],
            })
        joined = [t for t in teams if t["id"] in on_project]
        others = sorted((t for t in teams if t["id"] not in on_project), key=lambda t: t["weeks"])
        people = sum(t["member_count"] for t in joined)

        self.body.addLayout(tile_row(
            stat_tile("Teams on project", str(len(joined)), f"out of {len(teams)} teams"),
            stat_tile("People", str(people), f"≈ {res.people:.1f} full-time once shared with other projects"),
            stat_tile("Work left at this staffing",
                      f"{res.weeks_needed:.1f} weeks" if people else "—", res.label, res.tone),
        ))
        self.body.addWidget(label(res.explanation, "small", wrap=True))

        left = Card(f"On this project ({len(joined)})", "Removing a team deletes its unfinished tasks here.")
        if not joined:
            left.add(empty("No teams yet. Add one from the list on the right."))
        for t in joined:
            detail = f"{t['leader_name'] or 'No leader'} · {t['member_count']} people · "
            detail += f"{t['open_here']} open task{'s' if t['open_here'] != 1 else ''} here"
            left.add(self._row(t, detail, button("Remove", lambda _=False, t=t: self._remove(project_id, t),
                                                  "danger")))

        right = Card("Other teams", "Sorted by how much room they have. Bar = open work; dashed line = one week.")
        if not others:
            right.add(empty("Every team is already on this project."))
        scale = max([1.5] + [t["weeks"] for t in others])
        for t in others:
            busy = f"Also on {', '.join(t['projects'])}" if t["projects"] else "No other live projects"
            text, tone = team_load(t["weeks"])
            bar = QHBoxLayout()
            bar.setSpacing(8)
            bar.addWidget(LoadBar(round(t["weeks"] * 100), scale * 100, 100, tone), 1)
            bar.addWidget(badge(text, tone))
            right.add(self._row(t, f"{t['member_count']} people · {busy}",
                                button("Add", lambda _=False, t=t: self._add(project_id, t), "primary"), bar))

        cols = QHBoxLayout()
        cols.setSpacing(14)
        cols.addWidget(left, 1)
        cols.addWidget(right, 1)
        self.body.addLayout(cols)

    @staticmethod
    def _row(team, detail: str, action, extra=None) -> QFrame:
        row = QFrame()
        row.setObjectName("pickedRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(14, 10, 10, 10)
        h.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label(team["name"], "taskTitle", plain=True))
        text.addWidget(label(detail, "small", wrap=True, plain=True))
        if extra is not None:
            text.addLayout(extra)
        h.addLayout(text, 1)
        h.addWidget(action, 0, Qt.AlignVCenter)
        return row

    def _current(self, project_id: int) -> set:
        return {t["id"] for t in org.project_teams(self.ctx.db, project_id)}

    def _add(self, project_id: int, team) -> None:
        if attempt(self, org.set_project_teams, self.ctx.db, self.ctx.user, project_id,
                   self._current(project_id) | {team["id"]}):
            QTimer.singleShot(0, self.refresh)  # the clicked button is deleted by the rebuild

    def _remove(self, project_id: int, team) -> None:
        if team["open_here"] and not confirm(
                self, f"Remove {team['name']}? Its {team['open_here']} unfinished task(s) on this project "
                      "will be deleted.", "Remove"):
            return
        if attempt(self, org.set_project_teams, self.ctx.db, self.ctx.user, project_id,
                   self._current(project_id) - {team["id"]}):
            QTimer.singleShot(0, self.refresh)
