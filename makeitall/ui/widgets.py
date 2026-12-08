"""
Reusable page building blocks: page shell, cards, stat tiles, badges, bars,
tables, form dialogs and error handling.

Pages are written as "describe what to show" using these, so a page file reads
like a layout description rather than a pile of Qt boilerplate.
"""
from __future__ import annotations

import html
from datetime import date
from typing import Callable

from PySide6.QtCore import QDate, QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QCompleter, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QToolTip, QVBoxLayout, QWidget,
)

from ..services import ServiceError
from .navkit import font as font_px
from .theme import C, TONE, TRACK


# =============================================================================
# Small helpers
# =============================================================================
def label(text: str = "", name: str = "", wrap: bool = False, plain: bool = False) -> QLabel:
    """plain=True for anything a USER typed. QLabel otherwise guesses whether text is
    HTML, so a post containing "<b>" or "<img src=...>" would be rendered as markup -
    the desktop-app cousin of a cross-site-scripting bug."""
    lbl = QLabel(text)
    if plain:
        lbl.setTextFormat(Qt.PlainText)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def button(text: str, on_click: Callable | None = None, kind: str = "") -> QPushButton:
    """kind: "" (secondary), "primary", "danger" or "link" - matched by QSS [kind="..."]."""
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    if kind:
        b.setProperty("kind", kind)
    if on_click:
        b.clicked.connect(lambda _checked=False: on_click())
    return b


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("hr")
    line.setFixedHeight(1)
    return line


def clear_layout(layout: QLayout) -> None:
    """Remove and delete everything in a layout, including nested layouts."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()  # deleted safely once control returns to Qt
        elif item.layout() is not None:
            clear_layout(item.layout())


def fmt_date(iso: str | None) -> str:
    if not iso:
        return "—"
    d = date.fromisoformat(iso[:10])
    # (not strftime("%-d"): that flag doesn't exist on Windows)
    return f"{d.day} {d:%b}" if d.year == date.today().year else f"{d.day} {d:%b %Y}"


def due_text(iso: str | None, status: str = "todo") -> tuple:
    """("due in 3 days", tone) - a friendlier due date for task lists."""
    if not iso:
        return "No due date", "neutral"
    if status == "done":
        return f"Due {fmt_date(iso)}", "neutral"
    days = (date.fromisoformat(iso) - date.today()).days
    if days < 0:
        return f"{-days} day{'s' if days != -1 else ''} overdue", "bad"
    if days == 0:
        return "Due today", "warn"
    if days <= 3:
        return f"Due in {days} day{'s' if days != 1 else ''}", "warn"
    return f"Due {fmt_date(iso)}", "neutral"


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


# =============================================================================
# Errors: every user action goes through attempt()
# =============================================================================
def attempt(parent: QWidget, fn: Callable, *args, **kwargs) -> bool:
    """Run a service call; show its ServiceError as a message box. True if it worked.

    Only ServiceError is caught: those are the user's mistakes (bad input, no
    permission) and their messages are written for users. Real bugs still crash
    loudly with a traceback, which is what you want while developing.
    """
    try:
        fn(*args, **kwargs)
        return True
    except ServiceError as exc:
        QMessageBox.warning(parent, "Can't do that", str(exc))
        return False


def confirm(parent: QWidget, question: str, action: str = "Delete") -> bool:
    box = QMessageBox(QMessageBox.Question, "Are you sure?", question, parent=parent)
    yes = box.addButton(action, QMessageBox.DestructiveRole)
    box.addButton("Cancel", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


# =============================================================================
# Page shell
# =============================================================================
class Page(QWidget):
    """Base for every page: a title row (with an `actions` area on the right) and a body.

    refresh() is called by the window every time the page is shown, so a page
    always reflects the latest data - no matter which other page changed it.
    """

    def __init__(self, ctx, title: str, subtitle: str = "", section: str = "", scroll: bool = True):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        inner = QWidget()
        inner.setObjectName("page")
        inner.setAttribute(Qt.WA_StyledBackground, True)
        col = QVBoxLayout(inner)
        col.setContentsMargins(32, 26, 32, 32)
        col.setSpacing(18)
        if scroll:
            area = QScrollArea()
            area.setObjectName("pageScroll")
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setWidget(inner)
            outer.addWidget(area)
        else:
            outer.addWidget(inner)

        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        if section:
            titles.addWidget(label(section.upper(), "pageSection"))
        self.title_row = QHBoxLayout()
        self.title_row.setSpacing(10)
        self.title_label = label(title, "pageTitle")
        self.title_row.addWidget(self.title_label)
        self.title_row.addStretch(1)
        titles.addLayout(self.title_row)
        self.subtitle = label(subtitle, "pageSubtitle", wrap=True)
        self.subtitle.setVisible(bool(subtitle))
        titles.addWidget(self.subtitle)
        head.addLayout(titles, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        col.addLayout(head)

        self.body = QVBoxLayout()
        self.body.setSpacing(18)
        col.addLayout(self.body, 1)
        if scroll:
            col.addStretch(0)

    def refresh(self) -> None:
        """Override: reload data from the database."""


class BuiltPage(Page):
    """A page that rebuilds its body from scratch on every refresh().

    Simplest possible approach: no keeping widgets in sync with data, just
    throw the old ones away and build new ones. Fast enough for a few dozen
    widgets, and it means there is no stale-state bug to write.
    """

    def refresh(self) -> None:
        clear_layout(self.body)
        try:
            self.build()
        except ServiceError as exc:
            self.body.addWidget(label(str(exc), "error", wrap=True))
        self.body.addStretch(1)

    def build(self) -> None:
        raise NotImplementedError


# =============================================================================
# Cards, tiles, badges
# =============================================================================
class Card(QFrame):
    """A white rounded panel. fill=True lets the body grow to the card's full height
    (for lists and editors); otherwise content sits at the top."""

    def __init__(self, title: str = "", subtitle: str = "", parent=None, fill: bool = False):
        super().__init__(parent)
        self.setObjectName("card")
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 18)
        col.setSpacing(12)
        if title or subtitle:
            head = QHBoxLayout()
            text = QVBoxLayout()
            text.setSpacing(2)
            if title:
                text.addWidget(label(title, "cardTitle"))
            if subtitle:
                text.addWidget(label(subtitle, "cardSubtitle", wrap=True))
            head.addLayout(text, 1)
            self.head_actions = QHBoxLayout()
            head.addLayout(self.head_actions)
            col.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        col.addLayout(self.body, 1 if fill else 0)
        if not fill:
            col.addStretch(1)  # if the card is taller than its content (e.g. in a grid), keep content at the top

    def add(self, item) -> "Card":
        if isinstance(item, QLayout):
            self.body.addLayout(item)
        else:
            self.body.addWidget(item)
        return self


def badge(text: str, tone: str = "neutral") -> QLabel:
    """A pill with a coloured dot AND a word: colour never carries meaning alone."""
    lbl = QLabel(f'<span style="color:{TONE.get(tone, tone)}">●</span>&nbsp;{text}')
    lbl.setObjectName("badge")
    lbl.setTextFormat(Qt.RichText)
    lbl.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
    # Rich-text labels under-report their width, so work it out from the font:
    # text + dot + the 9px left/right padding from the QSS rule for #badge.
    lbl.setMinimumWidth(QFontMetrics(font_px(12, QFont.Weight.Medium)).horizontalAdvance("●  " + text) + 22)
    return lbl


def stat_tile(caption: str, value: str, hint: str = "", tone: str | None = None,
              tasks: list | None = None, tasks_title: str = "", hint_tasks: list | None = None) -> QFrame:
    """A headline number. `tasks` makes the WHOLE tile clickable (e.g. an "Overdue: 3"
    tile); `hint_tasks` makes just the hint badge clickable (e.g. "2 overdue" under
    "Open tasks", where clicking the tile itself would suggest *all* open tasks)."""
    card = QFrame()
    card.setObjectName("card")
    col = QVBoxLayout(card)
    col.setContentsMargins(18, 16, 18, 16)
    col.setSpacing(4)
    col.addWidget(label(caption + ("  ›" if tasks else ""), "statCaption"))  # › = "click for the list"
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addWidget(label(value, "statValue"))
    row.addStretch(1)
    col.addLayout(row)
    if hint:
        if hint_tasks:
            hint += "  ›"  # a visual cue that this one can be clicked
        hint_w = badge(hint, tone) if tone else label(hint, "statHint", wrap=True)
        if hint_tasks:
            make_task_link(hint_w, hint_tasks, tasks_title or hint)
        row2 = QHBoxLayout()
        row2.addWidget(hint_w)
        row2.addStretch(1)
        col.addLayout(row2)
    if tasks:
        make_task_link(card, tasks, tasks_title or caption)
    return card


def tile_row(*tiles) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(14)
    for t in tiles:
        row.addWidget(t, 1)
    return row


def grid(widgets, columns: int = 2) -> QGridLayout:
    g = QGridLayout()
    g.setSpacing(14)
    for i, w in enumerate(widgets):
        g.addWidget(w, i // columns, i % columns)
    for c in range(columns):
        g.setColumnStretch(c, 1)
    return g


def empty(text: str) -> QLabel:
    lbl = label(text, "empty", wrap=True)
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


# =============================================================================
# Bars (custom painted - same technique as the sidebar rows in the prototypes)
# =============================================================================
class StackedBar(QWidget):
    """A horizontal bar split into segments [(label, value, colour), ...].

    Hover shows the segment's label and value. Segments are separated by a 2px
    gap of background colour so neighbouring colours never touch.
    """

    def __init__(self, segments: list, height: int = 14, parent=None):
        super().__init__(parent)
        self.segments = [s for s in segments if s[1] > 0]
        self.total = sum(s[1] for s in self.segments)
        self.setFixedHeight(height)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)  # mouseMoveEvent without a button held down
        self._rects: list = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        if not self.total:
            p.setBrush(QColor(TRACK))
            p.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)
            return
        gap = 2
        usable = w - gap * (len(self.segments) - 1)
        x = 0.0
        self._rects = []
        for i, (name, value, colour) in enumerate(self.segments):
            seg_w = max(2.0, usable * value / self.total)
            rect = QRectF(x, 0, seg_w, h)
            self._rects.append((rect, name, value))
            p.setBrush(QColor(colour))
            p.drawPath(_bar_path(rect, left=i == 0, right=i == len(self.segments) - 1))
            x += seg_w + gap

    def mouseMoveEvent(self, event):
        for rect, name, value in self._rects:
            if rect.contains(event.position()):
                share = value / self.total if self.total else 0
                QToolTip.showText(event.globalPosition().toPoint(), f"{name}: {value} ({pct(share)})", self)
                return
        QToolTip.hideText()


def _bar_path(rect: QRectF, left: bool, right: bool, r: float = 4) -> QPainterPath:
    """Rectangle with rounded corners only on the outer ends of the whole bar."""
    path = QPainterPath()
    path.addRoundedRect(rect, r, r)
    if not (left and right):
        square = QPainterPath()
        if not left:
            square.addRect(QRectF(rect.left(), rect.top(), min(r, rect.width()), rect.height()))
        if not right:
            square.addRect(QRectF(rect.right() - min(r, rect.width()), rect.top(), min(r, rect.width()), rect.height()))
        path = path.united(square)
    return path


def legend(items: list) -> QHBoxLayout:
    """[(label, value, colour)] -> a row of swatches with text in the normal text colour."""
    row = QHBoxLayout()
    row.setSpacing(16)
    for name, value, colour in items:
        lbl = QLabel(f'<span style="color:{colour}">■</span>&nbsp;{name} '
                     f'<span style="color:{C.MUTED}">{value}</span>')
        lbl.setTextFormat(Qt.RichText)
        lbl.setObjectName("small")
        row.addWidget(lbl)
    row.addStretch(1)
    return row


PROGRESS = TONE["good"]  # progress is always the same green, everywhere


def progress_bar(prog, height: int = 10, marker: float | None = None, caption: bool = True) -> QWidget:
    """At-a-glance progress: a green bar that fills as work is finished, plus one
    line of text. `prog` is an analytics.Progress. The status breakdown is in the
    caption and the tooltip, for anyone who wants the detail."""
    from ..config import TASK_STATUSES
    box = QWidget()
    col = QVBoxLayout(box)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(6)
    breakdown = " · ".join(f"{prog.by_status.get(k, 0)} {name.lower()}" for k, name in TASK_STATUSES)
    row = QHBoxLayout()
    row.setSpacing(10)
    row.addWidget(Meter(prog.pct, PROGRESS, marker, f"{pct(prog.pct)} of difficulty points done\n{breakdown}",
                        height=height), 1)
    row.addWidget(label(pct(prog.pct), "meterValue"))
    col.addLayout(row)
    if caption:
        line = QHBoxLayout()
        line.setSpacing(4)
        line.addWidget(label(f"{prog.done} of {prog.total} tasks done", "small"))
        if prog.overdue:
            line.addWidget(label("·", "small"))
            line.addWidget(task_link(f"{prog.overdue} overdue", prog.overdue_tasks, "Overdue tasks"))
        line.addWidget(label(f"<span style='color:{C.FAINT}'>· {breakdown}</span>", "small"))
        line.addStretch(1)
        col.addLayout(line)
    # Expanding, or a table cell would leave the bar at its minimum width
    # (table() only lets Expanding widgets fill their cell).
    box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    return box


# =============================================================================
# Clickable counts: "2 overdue" -> hover to preview, click to see the tasks
# =============================================================================
PREVIEW_LIMIT = 6


def _task_line(t) -> str:
    who = t["assignee_name"] or "Unassigned"
    due = due_text(t["due_date"], t["status"])[0]
    return f"{html.escape(t['title'])} <span style='color:{C.FAINT}'>· {html.escape(who)} · {due}</span>"


class _TaskLink(QObject):
    """Behaviour that can be attached to ANY widget (label, badge, whole tile).

    This is composition rather than inheritance: instead of writing a
    ClickableLabel, ClickableBadge and ClickableTile subclass, one small object
    watches the widget's events through an event filter. It is parented to the
    widget, so Qt deletes it together with the widget.
    """

    def __init__(self, widget: QWidget, tasks: list, title: str):
        super().__init__(widget)
        self.tasks, self.title = list(tasks), title
        widget.setCursor(Qt.PointingHandCursor)
        widget.setAttribute(Qt.WA_Hover)  # lets QSS `:hover` rules apply to it
        widget.setProperty("taskLink", True)
        lines = "<br>".join("• " + _task_line(t) for t in self.tasks[:PREVIEW_LIMIT])
        more = len(self.tasks) - PREVIEW_LIMIT
        if more > 0:
            lines += f"<br>…and {more} more"
        widget.setToolTip(f"<b>{html.escape(title)}</b><br>{lines}"
                          f"<br><span style='color:{C.FAINT}'>Click to see the details</span>")
        widget.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if (event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton
                and obj.rect().contains(event.position().toPoint())):
            show_task_list(obj, self.tasks, self.title)
            return True
        return False


def make_task_link(widget: QWidget, tasks: list, title: str) -> QWidget:
    """Make `widget` show `tasks` on hover (preview) and click (full list)."""
    if tasks:
        _TaskLink(widget, tasks, title)
    return widget


def task_link(text: str, tasks: list, title: str, tone: str = "bad", name: str = "small") -> QLabel:
    """Inline text like "2 overdue", underlined so it looks clickable."""
    lbl = label(f"<span style='color:{TONE.get(tone, tone)}; text-decoration: underline'>{html.escape(text)}</span>",
                name)
    lbl.setTextFormat(Qt.RichText)
    return make_task_link(lbl, tasks, title)


def count_cell(tasks: list, title: str, tone: str = "bad"):
    """For a table column of counts: a clickable number, or a plain "0"."""
    return task_link(str(len(tasks)), tasks, title, tone, "") if tasks else "0"


def _find_ctx(widget: QWidget):
    """Walk up the parent chain to the page that owns this widget and borrow its
    AppContext (database, user, navigation). Saves threading ctx through every
    helper just so a label can open a task."""
    w = widget
    while w is not None:
        if getattr(w, "ctx", None) is not None and isinstance(w, Page):
            return w, w.ctx
        w = w.parentWidget()
    return None, None


def show_task_list(anchor: QWidget, tasks: list, title: str) -> None:
    page, ctx = _find_ctx(anchor)
    dlg = QDialog(anchor.window())
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(760)
    col = QVBoxLayout(dlg)
    col.setContentsMargins(22, 20, 22, 18)
    col.setSpacing(10)
    col.addWidget(label(title, "h2", plain=True))
    col.addWidget(label(f"{len(tasks)} task{'s' if len(tasks) != 1 else ''}", "small"))
    changed = []

    def open_one(task_id: int) -> None:
        from .pages.tasks import open_task  # imported here: pages.tasks imports this module
        if open_task(dlg, ctx, task_id):
            changed.append(task_id)
            dlg.accept()  # the list is now out of date; the page refreshes below

    rows = []
    for t in tasks:
        row = [t["title"], f"{t['project_name']} · {t['team_name']}", t["assignee_name"] or "Unassigned",
               badge(*due_text(t["due_date"], t["status"]))]
        if ctx is not None:
            row.append(button("Open", lambda _=False, i=t["id"]: open_one(i), "link"))
        rows.append(row)
    headers = ["Task", "Project · team", "Assigned to", "Due"] + ([""] if ctx is not None else [])
    tbl = table(headers, rows, stretch_col=0)
    if len(rows) > 8:  # long lists scroll inside the dialog instead of growing off-screen
        tbl.setFixedHeight(tbl.horizontalHeader().sizeHint().height() + ROW_HEIGHT * 8 + 4)
        tbl.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    col.addWidget(tbl)
    close = QDialogButtonBox(QDialogButtonBox.Close)
    close.rejected.connect(dlg.reject)
    col.addWidget(close)
    dlg.exec()
    if changed and page is not None:
        QTimer.singleShot(0, page.refresh)


class Meter(QWidget):
    """A single progress bar (0-1) with an optional thin marker line, e.g. "time elapsed"."""

    def __init__(self, value: float, colour: str = TONE["good"], marker: float | None = None,
                 tooltip: str = "", height: int = 8, parent=None):
        super().__init__(parent)
        self.value, self.colour, self.marker = max(0.0, min(1.0, value)), colour, marker
        self.setFixedHeight(height + (6 if marker is not None else 0))
        self.bar_h = height
        self.setMinimumWidth(80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if tooltip:
            self.setToolTip(tooltip)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        top = (self.height() - self.bar_h) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TRACK))
        p.drawRoundedRect(QRectF(0, top, w, self.bar_h), self.bar_h / 2, self.bar_h / 2)
        if self.value > 0:
            p.setBrush(QColor(self.colour))
            p.drawRoundedRect(QRectF(0, top, max(self.bar_h, w * self.value), self.bar_h),
                              self.bar_h / 2, self.bar_h / 2)
        if self.marker is not None:
            x = max(1.0, min(w - 1.0, w * self.marker))
            p.setPen(QPen(QColor(C.TEXT), 2))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))


class LoadBar(QWidget):
    """Open points for one person, on a shared scale, with a tick at one week of capacity."""

    def __init__(self, points: int, scale_max: float, capacity: int, tone: str, parent=None):
        super().__init__(parent)
        self.points, self.scale_max, self.capacity, self.tone = points, max(scale_max, 1), capacity, tone
        self.setFixedHeight(16)
        self.setMinimumWidth(120)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), 10
        top = (self.height() - h) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TRACK))
        p.drawRoundedRect(QRectF(0, top, w, h), 4, 4)
        if self.points:
            p.setBrush(QColor(TONE.get(self.tone, TONE["neutral"])))  # green / amber / red at a glance
            p.drawRoundedRect(QRectF(0, top, max(4.0, w * self.points / self.scale_max), h), 4, 4)
        x = w * self.capacity / self.scale_max
        if x < w:
            p.setPen(QPen(QColor(C.TEXT_2), 1.5, Qt.DashLine))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))


def workload_card(loads: list, title: str = "Workload", subtitle: str = "") -> Card:
    """One row per person: name | bar | points & weeks | level badge. Sorted by name (see analytics)."""
    from ..config import POINTS_PER_PERSON_WEEK
    card = Card(title, subtitle or f"Open difficulty points per person. Dashed line = one week of work "
                                    f"({POINTS_PER_PERSON_WEEK} points).")
    if not loads:
        return card.add(empty("No members yet."))
    scale = max([POINTS_PER_PERSON_WEEK * 2] + [m.open_points for m in loads])
    g = QGridLayout()
    g.setHorizontalSpacing(14)
    g.setVerticalSpacing(10)
    for r, m in enumerate(loads):
        g.addWidget(label(m.user.name), r, 0)
        bar = LoadBar(m.open_points, scale, POINTS_PER_PERSON_WEEK, m.level[1])
        bar.setToolTip(f"{m.user.name}: {m.open_tasks} open tasks, {m.open_points} points "
                       f"({m.weeks:.1f} weeks), {m.in_progress} in progress, {m.overdue} overdue")
        g.addWidget(bar, r, 1)
        g.addWidget(label(f"{m.open_points} pts · {m.weeks:.1f} wk", "small"), r, 2)
        g.addWidget(badge(*m.level), r, 3)
    g.setColumnStretch(1, 1)
    return card.add(g)


# =============================================================================
# Tables
# =============================================================================
CELL_PAD_X, CELL_PAD_Y = 8, 6  # must match `QTableWidget::item { padding: ... }` in theme.py
ROW_HEIGHT = 48                  # a 34px combo box + 2 x CELL_PAD_Y, with a little air


class _Table(QTableWidget):
    """QTableWidget that sizes its widget columns once it's on screen.

    Gotcha: ResizeToContents only measures text items, not widgets placed in
    cells with setCellWidget, and a widget's size hint isn't reliable until it
    has been shown and styled. So: measure again on the first show."""

    widget_cols: set = set()
    stretch_col = 0

    def showEvent(self, event):
        super().showEvent(event)
        # Bound method of a QObject: if the table is deleted first, Qt just skips the call.
        QTimer.singleShot(0, self.fit_widget_columns)

    def fit_widget_columns(self) -> None:
        header = self.horizontalHeader()
        for c in self.widget_cols - {self.stretch_col}:
            widths = [self.cellWidget(r, c).sizeHint().width() for r in range(self.rowCount()) if self.cellWidget(r, c)]
            header.setSectionResizeMode(c, QHeaderView.Interactive)
            # + the cell padding from the QSS rule `QTableWidget::item { padding: 6px 8px }`:
            # Qt shrinks cell widgets by the item padding as well.
            self.setColumnWidth(c, max(widths + [header.sectionSizeHint(c)]) + 2 * CELL_PAD_X + 2)


def table(headers: list, rows: list, stretch_col: int = 0, min_height: int = 0) -> QTableWidget:
    """A read-only table. Cells may be strings or widgets (badges, buttons, combos)."""
    t = _Table(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setFocusPolicy(Qt.NoFocus)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    widget_cols = set()
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if isinstance(value, QWidget):
                holder = QWidget()
                lay = QHBoxLayout(holder)
                lay.setContentsMargins(0, 0, 0, 0)  # the cell padding already spaces it
                lay.addWidget(value)
                if value.sizePolicy().horizontalPolicy() != QSizePolicy.Expanding:
                    lay.addStretch(1)  # keep buttons/badges their natural size, left-aligned
                t.setCellWidget(r, c, holder)
                widget_cols.add(c)
            else:
                t.setItem(r, c, QTableWidgetItem("" if value is None else str(value)))
    t.widget_cols, t.stretch_col = widget_cols, stretch_col
    header = t.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    # Size to fit all rows: these tables live inside a scrolling page, and a
    # table with its own scrollbar inside a scrolling page is awkward to use.
    height = header.sizeHint().height() + ROW_HEIGHT * len(rows) + 4
    t.setFixedHeight(max(height, min_height))
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return t


# =============================================================================
# Forms
# =============================================================================
class DateField(QWidget):
    """An optional date: a checkbox to turn it on, and a calendar date picker."""

    def __init__(self, iso: str | None = None, default_days: int = 7, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.enabled = QCheckBox("Set")
        self.edit = QDateEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("d MMM yyyy")
        start = QDate.fromString(iso, "yyyy-MM-dd") if iso else QDate.currentDate().addDays(default_days)
        self.edit.setDate(start)
        self.enabled.setChecked(bool(iso))
        self.edit.setEnabled(bool(iso))
        self.enabled.toggled.connect(self.edit.setEnabled)
        row.addWidget(self.enabled)
        row.addWidget(self.edit, 1)

    def set_value(self, iso: str | None) -> None:
        self.enabled.setChecked(bool(iso))
        if iso:
            self.edit.setDate(QDate.fromString(iso, "yyyy-MM-dd"))

    def value(self) -> str | None:
        return self.edit.date().toString("yyyy-MM-dd") if self.enabled.isChecked() else None


def combo(items: list, current=None) -> QComboBox:
    """items: [(text, data)]. Select the item whose data == current."""
    box = QComboBox()
    for text, data in items:
        box.addItem(text, data)
    if current is not None:
        i = box.findData(current)
        if i >= 0:
            box.setCurrentIndex(i)
    return box


class CheckList(QWidget):
    """A vertical list of checkboxes: [(text, data)] -> checked data values."""

    def __init__(self, items: list, checked=(), columns: int = 2, parent=None):
        super().__init__(parent)
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(18)
        self.boxes = []
        checked = set(checked)
        rows = (len(items) + columns - 1) // columns or 1
        for i, (text, data) in enumerate(items):
            cb = QCheckBox(text.replace("&", "&&"))  # a lone & would mark a keyboard shortcut
            cb.setChecked(data in checked)
            cb.setProperty("value", data)
            self.boxes.append(cb)
            g.addWidget(cb, i % rows, i // rows)  # fill down the columns

    def values(self) -> list:
        return [cb.property("value") for cb in self.boxes if cb.isChecked()]

    def set_values(self, values) -> None:
        values = set(values)
        for cb in self.boxes:
            cb.setChecked(cb.property("value") in values)


class FormDialog(QDialog):
    """A dialog with a form. `on_save` is called with no arguments when Save is
    pressed; if it raises ServiceError the message appears in the dialog and it
    stays open, so the user can fix their input instead of retyping it."""

    def __init__(self, parent: QWidget, title: str, on_save: Callable, save_text: str = "Save"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        self.on_save = on_save
        col = QVBoxLayout(self)
        col.setContentsMargins(22, 20, 22, 18)
        col.setSpacing(14)
        col.addWidget(label(title, "h2"))
        self.form = QFormLayout()
        self.form.setSpacing(10)
        self.form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        col.addLayout(self.form)
        self.error = label("", "error", wrap=True)
        self.error.hide()
        col.addWidget(self.error)
        buttons = QDialogButtonBox()
        save = buttons.addButton(save_text, QDialogButtonBox.AcceptRole)
        save.setProperty("kind", "primary")
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        col.addWidget(buttons)

    def add(self, text: str, widget: QWidget) -> QWidget:
        self.form.addRow(text, widget)
        return widget

    def _save(self) -> None:
        try:
            self.on_save()
        except ServiceError as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.accept()


class PeoplePicker(QWidget):
    """Choose any number of people by typing - scales to thousands of employees,
    unlike a checkbox per person.

    A QCompleter attached to a QLineEdit shows matching names as you type
    (anywhere in the text, case-insensitive: "wal" finds "Emma Walsh").
    Picking one adds them to the list below, where each has a Remove button.
    """

    changed = Signal()

    def __init__(self, people: list, selected=(), parent=None):
        """people: [(user_id, name, detail)], e.g. detail = "Employee · Web"."""
        super().__init__(parent)
        self.people = {uid: (name, detail) for uid, name, detail in people}
        self.selected = [uid for uid in selected if uid in self.people]
        self._by_text = {f"{name}  ·  {detail}": uid for uid, (name, detail) in self.people.items()}

        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Type a name to add someone…")
        self.search.setClearButtonEnabled(True)
        self.completer = QCompleter(sorted(self._by_text), self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains)
        self.completer.setMaxVisibleItems(8)
        popup = self.completer.popup()
        popup.setObjectName("completerPopup")
        popup.setItemDelegate(QStyledItemDelegate(popup))  # so the QSS ::item rules apply (see ComboPolisher)
        self.completer.activated.connect(self._picked)
        self.search.setCompleter(self.completer)
        self.search.returnPressed.connect(lambda: self._picked(self.search.text()))
        col.addWidget(self.search)
        self.count = label("", "small")
        col.addWidget(self.count)
        self.list = QVBoxLayout()
        self.list.setSpacing(4)
        col.addLayout(self.list)
        self._rebuild()

    def _picked(self, text: str) -> None:
        uid = self._by_text.get(text)
        if uid is None:  # Enter on a partial name: take the first match, if any
            matches = [t for t in self._by_text if text.strip().lower() in t.lower()] if text.strip() else []
            uid = self._by_text[matches[0]] if len(matches) == 1 else None
        if uid is not None and uid not in self.selected:
            self.selected.append(uid)
            self._rebuild()
            self.changed.emit()
        # The completer writes the chosen text into the box AFTER this signal,
        # so clear it on the next pass of the event loop.
        QTimer.singleShot(0, self.search.clear)

    def _remove(self, uid: int) -> None:
        self.selected.remove(uid)
        self._rebuild()
        self.changed.emit()

    def _rebuild(self) -> None:
        clear_layout(self.list)
        for uid in sorted(self.selected, key=lambda u: self.people[u][0]):
            name, detail = self.people[uid]
            row = QHBoxLayout()
            row.addWidget(label(name, plain=True))
            row.addWidget(label(detail, "small", plain=True))
            row.addStretch(1)
            row.addWidget(button("Remove", lambda uid=uid: self._remove(uid), "link"))
            holder = QFrame()
            holder.setObjectName("pickedRow")
            holder.setLayout(row)
            row.setContentsMargins(10, 2, 4, 2)
            self.list.addWidget(holder)
        n = len(self.selected)
        self.count.setText(f"{n} member{'s' * (n != 1)}" if n else "Nobody added yet.")

    def values(self) -> list:
        return list(self.selected)


# =============================================================================
# Shared "which team / project?" picker
# =============================================================================
class EntityPicker(QComboBox):
    """The team or project selector at the top of insight pages.

    The choice is stored on ctx.selection[kind], which every page in the
    category shares: pick "Web" on the Overview tab, switch to the Workload
    tab, and it's still showing Web.
    """

    picked = Signal()

    def __init__(self, ctx, kind: str, options: Callable):
        super().__init__()
        self.ctx, self.kind, self.options = ctx, kind, options
        self.setMinimumWidth(220)
        self.currentIndexChanged.connect(self._changed)
        self._loading = False

    def reload(self) -> int | None:
        """Refill from `options()` (a list of rows with id + name). Returns the selected id."""
        self._loading = True  # don't treat our own refill as the user picking something
        self.clear()
        for row in self.options():
            self.addItem(row["name"], row["id"])
        i = self.findData(self.ctx.selection.get(self.kind))
        self.setCurrentIndex(i if i >= 0 else 0)
        self._loading = False
        self.ctx.selection[self.kind] = self.currentData()
        return self.currentData()

    def _changed(self, _index: int) -> None:
        if not self._loading:
            self.ctx.selection[self.kind] = self.currentData()
            self.picked.emit()
