"""
Task pages: Kanban board, task creation, task assignment, picking up work, My tasks.

The Kanban board uses Qt's drag-and-drop system:
  1. A TaskCard notices the mouse moved far enough while pressed, and starts a
     QDrag carrying the task id as MIME data (the same mechanism as dragging
     files between apps, just with our own made-up MIME type).
  2. A Column accepts drags carrying that MIME type (dragEnterEvent) and, on
     dropEvent, emits `dropped(task_id, status)`.
  3. The page asks the service layer to change the status. The service checks
     permission, so dropping someone else's task is refused there, not just
     hidden here.
"""
from __future__ import annotations

from PySide6.QtCore import QMimeData, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QSizePolicy, QLineEdit, QScrollArea, QTextEdit,
    QVBoxLayout, QWidget,
)

from ...config import DIFFICULTY, DIFFICULTY_SHORT, POINTS_PER_PERSON_WEEK, STATUS_LABEL, TASK_STATUSES
from ...services import ServiceError, analytics, org
from ...services import tasks as svc
from ..navkit import proposed_pill
from ..theme import STATUS_RAMP
from ..widgets import (
    BuiltPage, Card, DateField, EntityPicker, FormDialog, Page, attempt, badge, button, clear_layout, combo,
    confirm, due_text, empty, fmt_date, label, table, workload_card,
)

MIME = "application/x-makeitall-task"


def pips(difficulty: int) -> str:
    return "●" * difficulty + "○" * (5 - difficulty)


def difficulty_items() -> list:
    return [(f"{d} - {text}", d) for d, text in DIFFICULTY.items()]


def assignee_items(ctx, team_id: int, with_load: bool = True) -> list:
    """[("Unassigned", None), ("Sam Lee  (7 pts open)", 12), ...] for an assignee combo."""
    items = [("Unassigned", None)]
    if with_load and org.can_manage_team(ctx.db, ctx.user, team_id):
        for m in analytics.team_workload(ctx.db, ctx.user, team_id):
            items.append((f"{m.user.name}   ({m.open_points} pts open)", m.user.id))
    else:
        items += [(u.name, u.id) for u in org.team_members(ctx.db, team_id)]
    return items


# =============================================================================
# Task details dialog (used by the board, My tasks and assignment pages)
# =============================================================================
def open_task(parent, ctx, task_id: int) -> bool:
    """Show a task. Leaders/managers can edit everything; others can update their own
    task's status, or pick up / hand back. Returns True if anything changed."""
    db, user = ctx.db, ctx.user
    task = svc.get_task(db, task_id)
    if org.can_manage_team(db, user, task["team_id"]):
        return _edit_task_dialog(parent, ctx, task)

    dlg = QDialog(parent)
    dlg.setWindowTitle(task["title"])
    dlg.setMinimumWidth(460)
    col = QVBoxLayout(dlg)
    col.setContentsMargins(22, 20, 22, 18)
    col.setSpacing(10)
    col.addWidget(label(f"{task['project_name']} · {task['team_name']}".upper(), "pageSection", plain=True))
    col.addWidget(label(task["title"], "h2", wrap=True, plain=True))
    if task["description"]:
        col.addWidget(label(task["description"], wrap=True, plain=True))
    facts = QHBoxLayout()
    facts.addWidget(badge(STATUS_LABEL[task["status"]], STATUS_RAMP[task["status"]]))
    facts.addWidget(badge(f"{task['area']}", "neutral"))
    facts.addWidget(badge(f"Difficulty {task['difficulty']} · {DIFFICULTY_SHORT[task['difficulty']]}", "neutral"))
    facts.addWidget(badge(*due_text(task["due_date"], task["status"])))
    facts.addStretch(1)
    col.addLayout(facts)
    col.addWidget(label(f"Assigned to: {task['assignee_name'] or 'nobody yet'}", "small", plain=True))
    changed = []

    def act(fn, *args):
        if attempt(dlg, fn, db, user, task_id, *args):
            changed.append(True)
            dlg.accept()

    row = QHBoxLayout()
    if task["assignee_id"] == user.id and task["status"] != "done":
        status = combo([(name, key) for key, name in TASK_STATUSES], task["status"])
        row.addWidget(label("Status"))
        row.addWidget(status)
        row.addWidget(button("Update", lambda: act(svc.set_status, status.currentData()), "primary"))
        if task["status"] == "todo":
            row.addWidget(button("Hand back", lambda: act(svc.assign_task, None)))
    elif task["assignee_id"] is None and task["status"] != "done":
        row.addWidget(button("Pick up this task", lambda: act(svc.assign_task, user.id), "primary"))
    row.addStretch(1)
    row.addWidget(button("Close", dlg.reject))
    col.addLayout(row)
    dlg.exec()
    return bool(changed)


def _edit_task_dialog(parent, ctx, task) -> bool:
    db, user = ctx.db, ctx.user
    title = QLineEdit(task["title"])
    desc = QTextEdit()
    desc.setAcceptRichText(False)
    desc.setPlainText(task["description"])
    desc.setFixedHeight(90)
    area = combo([(a, a) for a in svc.known_areas(db)], task["area"])
    area.setEditable(True)
    difficulty = combo(difficulty_items(), task["difficulty"])
    due = DateField(task["due_date"])
    assignee = combo(assignee_items(ctx, task["team_id"]), task["assignee_id"])
    status = combo([(name, key) for key, name in TASK_STATUSES], task["status"])

    def save():
        svc.update_task(db, user, task["id"], title.text(), desc.toPlainText(), area.currentText(),
                        difficulty.currentData(), due.value())
        if assignee.currentData() != task["assignee_id"]:
            svc.assign_task(db, user, task["id"], assignee.currentData())
        if status.currentData() != task["status"]:
            svc.set_status(db, user, task["id"], status.currentData())

    dlg = FormDialog(parent, "Edit task", save)
    dlg.add("Project", label(f"{task['project_name']} · {task['team_name']}", plain=True))
    dlg.add("Title", title)
    dlg.add("Description", desc)
    dlg.add("Skill area", area)
    dlg.add("Difficulty", difficulty)
    dlg.add("Due date", due)
    dlg.add("Assigned to", assignee)
    dlg.add("Status", status)
    deleted = []

    def delete():
        if confirm(dlg, f'Delete "{task["title"]}"? This can\'t be undone.'):
            if attempt(dlg, svc.delete_task, db, user, task["id"]):
                deleted.append(True)
                dlg.reject()

    dlg.form.addRow("", button("Delete task", delete, "danger"))
    return bool(dlg.exec()) or bool(deleted)


# =============================================================================
# Kanban board
# =============================================================================
class TaskCard(QFrame):
    opened = Signal(int)
    takeOn = Signal(int)

    def __init__(self, task, draggable: bool, mine: bool, can_take: bool = False):
        super().__init__()
        self.setObjectName("taskCard")
        # Fixed height = its natural height. Without this a full column squashes the
        # cards (word-wrapped labels report a tiny minimum height) instead of scrolling.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setProperty("mine", mine)
        self.task_id = task["id"]
        self.draggable = draggable
        self._press = None
        self.setCursor(Qt.OpenHandCursor if draggable else Qt.PointingHandCursor)
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 10, 12, 10)
        col.setSpacing(6)
        title = label(task["title"], "taskTitle", wrap=True, plain=True)
        col.addWidget(title)
        col.addWidget(label(f"{task['project_name']} · {task['area']}", "small", plain=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        diff = label(pips(task["difficulty"]), "small")
        diff.setToolTip(f"Difficulty {task['difficulty']}: {DIFFICULTY[task['difficulty']]}")
        row.addWidget(diff)
        row.addStretch(1)
        text, tone = due_text(task["due_date"], task["status"])
        if task["status"] != "done" and tone != "neutral":
            row.addWidget(badge(text, tone))
        else:
            row.addWidget(label(fmt_date(task["due_date"]) if task["due_date"] else "", "small"))
        col.addLayout(row)
        if task["assignee_name"]:
            col.addWidget(label("👤 " + task["assignee_name"], "small", plain=True))
        else:
            foot = QHBoxLayout()
            foot.addWidget(label("○ Unassigned", "small"))
            foot.addStretch(1)
            if can_take:
                take = button("Take on", lambda: self.takeOn.emit(self.task_id), "primary")
                take.setObjectName("takeOn")
                take.setToolTip("Assign this task to yourself")
                foot.addWidget(take)
            col.addLayout(foot)
        self.setToolTip("Double-click to open" + (" · drag to move" if draggable else ""))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # Only start a drag once the mouse has moved a few pixels: otherwise every
        # slightly shaky click would turn into a drag.
        if (not self.draggable or self._press is None
                or (event.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance()):
            return
        drag = QDrag(self)
        data = QMimeData()
        data.setData(MIME, str(self.task_id).encode())
        drag.setMimeData(data)
        drag.setPixmap(self.grab())  # a picture of the card follows the cursor
        drag.setHotSpot(self._press)
        self._press = None
        drag.exec(Qt.MoveAction)  # blocks until dropped. Don't touch `self` after this:
        #                           the board may have rebuilt and deleted this card.

    def mouseReleaseEvent(self, event):
        self._press = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.opened.emit(self.task_id)


class Column(QFrame):
    dropped = Signal(int, str)  # task id, new status

    def __init__(self, status: str, title: str):
        super().__init__()
        self.setObjectName("column")
        self.status = status
        self.setAcceptDrops(True)
        col = QVBoxLayout(self)
        col.setContentsMargins(10, 12, 10, 10)
        col.setSpacing(8)
        head = QHBoxLayout()
        dot = label("●")
        dot.setStyleSheet(f"color: {STATUS_RAMP[status]};")
        head.addWidget(dot)
        head.addWidget(label(title, "columnTitle"))
        head.addStretch(1)
        self.count = label("", "small")
        head.addWidget(self.count)
        col.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        inner = QWidget()
        self.cards = QVBoxLayout(inner)
        self.cards.setContentsMargins(0, 0, 4, 0)
        self.cards.setSpacing(8)
        scroll.setWidget(inner)
        col.addWidget(scroll, 1)

    def set_cards(self, cards: list, sections: list | None = None) -> None:
        """cards: a flat list, or pass `sections` = [(heading, [cards]), ...] instead."""
        clear_layout(self.cards)
        sections = sections if sections is not None else [("", cards)]
        total = 0
        for heading, group in sections:
            if heading and group:
                self.cards.addWidget(label(heading, "columnSection"))
            for c in group:
                self.cards.addWidget(c)
            total += len(group)
        self.cards.addStretch(1)
        self.count.setText(str(total))

    def _highlight(self, on: bool) -> None:
        self.setProperty("dropTarget", on)
        # A property used in QSS changed: ask the style to re-read it.
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()
            self._highlight(True)

    def dragLeaveEvent(self, event):
        self._highlight(False)

    def dropEvent(self, event):
        self._highlight(False)
        task_id = int(bytes(event.mimeData().data(MIME)).decode())
        event.acceptProposedAction()
        self.dropped.emit(task_id, self.status)


class KanbanPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Kanban board", scroll=False)
        self.picker = EntityPicker(ctx, "board_team", lambda: org.visible_teams(ctx.db, ctx.user))
        self.picker.picked.connect(self.refresh)
        self.project = QComboBox()
        self.project.setMinimumWidth(180)
        self.project.currentIndexChanged.connect(lambda _i: self._fill() if not self._loading else None)
        self.only_mine = QCheckBox("Only mine")
        self.only_mine.toggled.connect(lambda _on: self._fill())
        self.new_btn = button("+ New task", self._new_task, "primary")
        for w in (self.only_mine, self.project, self.picker, self.new_btn):
            self.actions.addWidget(w)
        self._loading = False

        self.board = QHBoxLayout()
        self.board.setSpacing(12)
        self.columns = {}
        for key, name in TASK_STATUSES:
            c = Column(key, name)
            c.dropped.connect(self._dropped)
            self.columns[key] = c
            self.board.addWidget(c, 1)
        self.message = label("", "empty")
        self.body.addWidget(self.message)
        self.body.addLayout(self.board, 1)

    def refresh(self) -> None:
        team_id = self.picker.reload()
        self._loading = True
        current = self.project.currentData()
        self.project.clear()
        self.project.addItem("All projects", None)
        if team_id is not None:
            for p in org.team_projects(self.ctx.db, team_id):
                self.project.addItem(p["name"], p["id"])
        i = self.project.findData(current)
        self.project.setCurrentIndex(max(0, i))
        self._loading = False
        self.new_btn.setVisible(team_id is not None and org.can_manage_team(self.ctx.db, self.ctx.user, team_id))
        self._fill()

    def _fill(self) -> None:
        team_id = self.picker.currentData()
        self.message.setVisible(team_id is None)
        if team_id is None:
            self.message.setText("You're not in a team yet. A manager can add you to one.")
            for c in self.columns.values():
                c.set_cards([])
            return
        db, user = self.ctx.db, self.ctx.user
        rows = svc.team_tasks(db, user, team_id, self.project.currentData())
        if self.only_mine.isChecked():  # "mine" still shows unassigned work you could take on
            rows = [t for t in rows if t["assignee_id"] in (user.id, None)]
        self.subtitle.setText("Drag a card to change its status. "
                              + ("You can move any task in this team." if org.can_manage_team(db, user, team_id)
                                 else "You can move tasks assigned to you, and take on unassigned ones."))
        self.subtitle.show()
        in_team = user.id in {u.id for u in org.team_members(db, team_id)}
        by_status = {key: [] for key, _ in TASK_STATUSES}
        unassigned = []
        for t in rows:
            free = t["assignee_id"] is None and t["status"] != "done"
            card = TaskCard(t, svc.can_move(db, user, t), t["assignee_id"] == user.id, can_take=free and in_team)
            card.opened.connect(self._open)
            card.takeOn.connect(self._take_on)
            # Unassigned work can't be in progress (nobody is doing it), so it all
            # lives at the top of To do, where people look for something to pick up.
            (unassigned if free else by_status[t["status"]]).append(card)
        self.columns["todo"].set_cards([], [("UNASSIGNED · ANYONE CAN TAKE THESE", unassigned),
                                            ("ASSIGNED", by_status["todo"])])
        for key in ("in_progress", "review", "done"):
            self.columns[key].set_cards(by_status[key])

    def _dropped(self, task_id: int, status: str) -> None:
        if svc.get_task(self.ctx.db, task_id)["status"] == status:
            return
        attempt(self, svc.set_status, self.ctx.db, self.ctx.user, task_id, status)
        # Rebuild after the drag has completely finished (see TaskCard.mouseMoveEvent).
        QTimer.singleShot(0, self._fill)

    def _open(self, task_id: int) -> None:
        if open_task(self, self.ctx, task_id):
            self._fill()

    def _take_on(self, task_id: int) -> None:
        attempt(self, svc.assign_task, self.ctx.db, self.ctx.user, task_id, self.ctx.user.id)
        QTimer.singleShot(0, self._fill)  # the button that sent this is about to be deleted

    def _new_task(self) -> None:
        self.ctx.selection["create_team"] = self.picker.currentData()
        self.ctx.navigate("Task board", "Task creation")


# =============================================================================
# Task creation (team leaders)
# =============================================================================
class TaskCreatePage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Create a task",
                         "Each task goes to exactly one person. Work for several people? Split it into "
                         "one task per person.")
        db = ctx.db
        row = QHBoxLayout()
        row.setSpacing(18)
        form_card = Card("Task details")
        self.team = EntityPicker(ctx, "create_team", lambda: org.insight_teams(db, ctx.user))
        self.team.picked.connect(self._team_changed)
        self.project = QComboBox()
        self.title = QLineEdit()
        self.title.setPlaceholderText("e.g. Add pagination to the search page")
        self.desc = QTextEdit()
        self.desc.setAcceptRichText(False)
        self.desc.setPlaceholderText("What does 'done' look like?")
        self.desc.setFixedHeight(100)
        self.area = QComboBox()
        self.area.setEditable(True)
        self.difficulty = combo(difficulty_items(), 3)
        self.due = DateField(default_days=7)
        self.due.enabled.setChecked(True)
        self.assignee = QComboBox()

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for text, w in [("Team", self.team), ("Project", self.project), ("Title", self.title),
                        ("Description", self.desc), ("Skill area", self.area), ("Difficulty", self.difficulty),
                        ("Due date", self.due), ("Assign to", self.assignee)]:
            form.addRow(text, w)
        form_card.add(form)
        self.feedback = label("", "notice", wrap=True)
        self.feedback.hide()
        form_card.add(self.feedback)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(button("Create task", self._create, "primary"))
        form_card.add(buttons)
        row.addWidget(form_card, 3, Qt.AlignTop)

        self.side = QVBoxLayout()
        row.addLayout(self.side, 2)
        row.setAlignment(self.side, Qt.AlignTop)
        self.body.addLayout(row)

    def refresh(self) -> None:
        self.team.reload()
        current = self.area.currentText()
        self.area.clear()
        self.area.addItems(svc.known_areas(self.ctx.db))
        if current:
            self.area.setCurrentText(current)
        self._team_changed()

    def _team_changed(self) -> None:
        team_id = self.team.currentData()
        self.project.clear()
        self.assignee.clear()
        clear_layout(self.side)
        if team_id is None:
            self.side.addWidget(empty("You don't lead any teams yet."))
            return
        for p in org.team_projects(self.ctx.db, team_id):
            if p["status"] != "completed":
                self.project.addItem(p["name"], p["id"])
        for text, uid in assignee_items(self.ctx, team_id):
            self.assignee.addItem(text, uid)
        loads = analytics.team_workload(self.ctx.db, self.ctx.user, team_id)
        self.side.addWidget(workload_card(loads, "Who has capacity?",
                                          f"Open points per person. Dashed line = one week ({POINTS_PER_PERSON_WEEK} pts)."))
        self.side.addStretch(1)

    def _create(self) -> None:
        if self.project.currentData() is None:
            self.feedback.setObjectName("error")
            self.feedback.setText("This team isn't on any active project. A manager allocates teams to projects.")
            self._restyle_feedback()
            return
        try:
            svc.create_task(self.ctx.db, self.ctx.user, self.team.currentData(), self.project.currentData(),
                            self.title.text(), self.desc.toPlainText(), self.area.currentText(),
                            self.difficulty.currentData(), self.due.value(), self.assignee.currentData())
        except ServiceError as exc:  # show it inline, right under the form
            self.feedback.setObjectName("error")
            self.feedback.setText(str(exc))
        else:
            self.feedback.setObjectName("notice")
            self.feedback.setText(f'Created "{self.title.text().strip()}". Add another, or see it on the board.')
            self.title.clear()
            self.desc.clear()
            self._team_changed()  # workload changed
        self._restyle_feedback()

    def _restyle_feedback(self) -> None:
        self.feedback.style().unpolish(self.feedback)
        self.feedback.style().polish(self.feedback)
        self.feedback.show()


# =============================================================================
# Task assignment (team leaders)
# =============================================================================
class TaskAssignPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Task assignment",
                         "Balance the work: change who a task is assigned to and watch the workload update.")
        self.picker = EntityPicker(ctx, "create_team", lambda: org.insight_teams(ctx.db, ctx.user))
        self.picker.picked.connect(self.refresh)
        self.actions.addWidget(self.picker)

    def build(self) -> None:
        team_id = self.picker.reload()
        if team_id is None:
            self.body.addWidget(empty("You don't lead any teams yet."))
            return
        db, user = self.ctx.db, self.ctx.user
        open_tasks = [t for t in svc.team_tasks(db, user, team_id) if t["status"] != "done"]
        people = assignee_items(self.ctx, team_id)
        rows = []
        for t in open_tasks:
            box = combo(people, t["assignee_id"])
            box.setMinimumWidth(230)
            box.currentIndexChanged.connect(lambda _i, t=t, box=box: self._assign(t["id"], box.currentData()))
            rows.append([t["title"], t["project_name"], t["area"], pips(t["difficulty"]),
                         badge(*due_text(t["due_date"], t["status"])), STATUS_LABEL[t["status"]], box])
        unassigned = sum(t["assignee_id"] is None for t in open_tasks)
        card = Card(f"Open tasks ({len(open_tasks)})",
                    f"{unassigned} not assigned yet." if unassigned else "Everything is assigned.")
        card.add(table(["Task", "Project", "Area", "Difficulty", "Due", "Status", "Assigned to"], rows)
                 if rows else empty("No open tasks. Create some under Task creation."))
        self.body.addWidget(card)
        self.body.addWidget(workload_card(analytics.team_workload(db, user, team_id)))

    def _assign(self, task_id: int, user_id) -> None:
        attempt(self, svc.assign_task, self.ctx.db, self.ctx.user, task_id, user_id)
        QTimer.singleShot(0, self.refresh)  # we're inside the combo's signal: rebuild afterwards


# =============================================================================
# Picking up work (employees) - a "?" page in the design doc
# =============================================================================
class PickUpPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "Task assignment",
                         "Pick up an unassigned task from one of your teams, or hand back one you haven't started.")
        self.title_row.insertWidget(1, proposed_pill())

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        free = svc.unassigned_tasks_for(db, user)
        rows = [[t["title"], t["team_name"], t["project_name"], pips(t["difficulty"]),
                 badge(*due_text(t["due_date"])), button("Pick up", lambda t=t: self._do(t["id"], user.id), "primary")]
                for t in free]
        self.body.addWidget(Card(f"Available ({len(free)})").add(
            table(["Task", "Team", "Project", "Difficulty", "Due", ""], rows) if rows
            else empty("Nothing is waiting to be picked up.")))
        mine = [t for t in svc.my_tasks(db, user) if t["status"] == "todo"]
        rows = [[t["title"], t["team_name"], t["project_name"], pips(t["difficulty"]),
                 badge(*due_text(t["due_date"])), button("Hand back", lambda t=t: self._do(t["id"], None))]
                for t in mine]
        self.body.addWidget(Card(f"Yours, not started ({len(mine)})").add(
            table(["Task", "Team", "Project", "Difficulty", "Due", ""], rows) if rows
            else empty("You have no unstarted tasks.")))

    def _do(self, task_id: int, assignee) -> None:
        attempt(self, svc.assign_task, self.ctx.db, self.ctx.user, task_id, assignee)
        QTimer.singleShot(0, self.refresh)


# =============================================================================
# My tasks
# =============================================================================
class MyTasksPage(BuiltPage):
    def __init__(self, ctx):
        super().__init__(ctx, "My tasks", "Everything assigned to you, across all your teams and projects.")
        self.show_done = QCheckBox("Show finished")
        self.show_done.toggled.connect(lambda _on: self.refresh())
        self.actions.addWidget(self.show_done)

    def build(self) -> None:
        db, user = self.ctx.db, self.ctx.user
        rows_data = svc.my_tasks(db, user, include_done=self.show_done.isChecked())
        open_points = sum(t["difficulty"] for t in rows_data if t["status"] != "done")
        rows = []
        for t in rows_data:
            status = combo([(name, key) for key, name in TASK_STATUSES], t["status"])
            status.currentIndexChanged.connect(lambda _i, t=t, s=status: self._set_status(t["id"], s.currentData()))
            rows.append([t["title"], t["project_name"], t["team_name"], t["area"], pips(t["difficulty"]),
                         badge(*due_text(t["due_date"], t["status"])), status,
                         button("Open", lambda t=t: self._open(t["id"]), "link")])
        card = Card(f"{len(rows_data)} task{'s' * (len(rows_data) != 1)}",
                    f"{open_points} difficulty points still open "
                    f"(about {open_points / POINTS_PER_PERSON_WEEK:.1f} weeks of work).")
        card.add(table(["Task", "Project", "Team", "Area", "Difficulty", "Due", "Status", ""], rows) if rows
                 else empty("Nothing assigned to you right now. Check the task board for work to pick up."))
        self.body.addWidget(card)

    def _set_status(self, task_id: int, status: str) -> None:
        attempt(self, svc.set_status, self.ctx.db, self.ctx.user, task_id, status)
        QTimer.singleShot(0, self.refresh)

    def _open(self, task_id: int) -> None:
        if open_task(self, self.ctx, task_id):
            self.refresh()
