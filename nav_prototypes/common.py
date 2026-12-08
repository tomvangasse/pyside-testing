"""
Shared building blocks for the three navigation prototypes.

Everything that is NOT the navigation idea itself lives here, so each nav_*.py
file can focus on one concept:

  * theme colours + the app-wide Qt stylesheet (QSS)
  * the navigation structure (views -> sections -> categories -> pages), from the design doc
  * small custom-painted widgets (icons, sidebar rows)
  * PageView: a placeholder page showing just the section and page title

Concepts worth noticing in this file:
  - Custom painting (paintEvent + QPainter) gives you pixel-level control that
    stylesheets can't, e.g. the sidebar rows, icons and chevrons.
  - Qt "properties" (PySide6.QtCore.Property) expose a Python attribute to Qt's
    meta-object system, which is what lets QPropertyAnimation animate it.
  - Pages are built lazily and cached (PageStack) - creating widgets is the
    slow part of most Qt UIs, so only build what the user actually opens.
"""
from __future__ import annotations  # allows `list[Sub]` style hints on Python 3.9

from dataclasses import dataclass

from PySide6.QtCore import (
    Property, QAbstractAnimation, QEasingCurve, QEvent, QPointF, QPropertyAnimation,
    QRectF, QSize, Qt,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
    QLabel, QLineEdit, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)


# =============================================================================
# Theme
# =============================================================================
class C:
    """Colour tokens. Keeping them in one place = consistent look + easy re-theming."""
    SIDEBAR_BG = "#0f1115"
    SIDEBAR_BORDER = "#1c1f26"
    SIDEBAR_TEXT = "#8b93a1"
    SIDEBAR_TEXT_HI = "#f2f3f5"
    SIDEBAR_MUTED = "#5c6370"
    SIDEBAR_HOVER = "#181b21"
    SIDEBAR_ACTIVE = "#20242c"
    SIDEBAR_GUIDE = "#272b34"
    ACCENT = "#6e6af6"
    ACCENT_HOVER = "#5d59ea"
    ACCENT_LIGHT = "#a9a6ff"
    ACCENT_SOFT = "#eeedff"
    BG = "#f6f7f9"
    CARD = "#ffffff"
    BORDER = "#e6e8ec"
    TEXT = "#111827"
    TEXT_2 = "#374151"
    MUTED = "#6b7280"
    FAINT = "#9ca3af"


COLOR_TOKENS = {k: v for k, v in vars(C).items() if not k.startswith("_")}

# QSS = Qt Style Sheets, a CSS-like language. `@TOKEN` gets replaced by the colour
# above (see apply_theme) so we don't have to fight f-string brace escaping.
BASE_QSS = """
QMainWindow { background: @BG; }
QWidget#content, QWidget#page { background: @BG; }

QLabel { color: @TEXT; background: transparent; }
QLabel[muted="true"] { color: @MUTED; }
QLabel#pageTitle { font-size: 26px; font-weight: 600; }
QLabel#pageSection { color: @FAINT; font-size: 11px; font-weight: 600; letter-spacing: 1px; }

QFrame#topbar { background: @CARD; border: none; border-bottom: 1px solid @BORDER; }

QLineEdit#search {
    background: @BG; border: 1px solid @BORDER; border-radius: 8px;
    padding: 7px 12px; color: @TEXT;
}
QLineEdit#search:focus { border: 1px solid @ACCENT; background: @CARD; }

QCheckBox { color: @TEXT_2; spacing: 8px; }

QLabel#proposed {
    background: #fdf3e1; color: #b45309; border-radius: 10px;
    padding: 2px 9px; font-size: 11px; font-weight: 600;
}
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(17, 24, 39, 0.18); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

/* ---- dark sidebar ---- */
QWidget#sidebar { background: @SIDEBAR_BG; border-right: 1px solid @SIDEBAR_BORDER; }
QWidget#sidebarBody,
QScrollArea#sidebarScroll,
QScrollArea#sidebarScroll > QWidget#qt_scrollarea_viewport { background: @SIDEBAR_BG; border: none; }
QWidget#sidebar QLabel { color: @SIDEBAR_TEXT_HI; }
QWidget#sidebar QLabel[muted="true"] { color: @SIDEBAR_MUTED; }
QWidget#sidebar QLabel#sectionLabel { color: @SIDEBAR_MUTED; font-size: 11px; font-weight: 600; }
QWidget#sidebar QFrame#divider { background: @SIDEBAR_BORDER; border: none; }
QScrollArea#sidebarScroll QScrollBar:vertical { width: 8px; }
QScrollArea#sidebarScroll QScrollBar::handle:vertical { background: rgba(255, 255, 255, 0.10); }
"""


def apply_theme(app: QApplication, extra_qss: str = "") -> None:
    """Install the base font + stylesheet. `extra_qss` lets each prototype add its own rules."""
    font = QFont(app.font())
    font.setPixelSize(13)
    app.setFont(font)
    qss = BASE_QSS + extra_qss
    # replace longest names first so @TEXT doesn't clobber @TEXT_2
    for name in sorted(COLOR_TOKENS, key=len, reverse=True):
        qss = qss.replace("@" + name, COLOR_TOKENS[name])
    app.setStyleSheet(qss)


def styled(widget: QWidget, name: str) -> QWidget:
    """Give a plain QWidget an objectName AND let QSS paint its background.

    Gotcha: plain QWidget subclasses ignore `background:` in stylesheets unless
    WA_StyledBackground is set. (QFrame and friends don't need this.)
    """
    widget.setObjectName(name)
    widget.setAttribute(Qt.WA_StyledBackground, True)
    return widget


def font(px: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(QApplication.font())
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


# =============================================================================
# Navigation structure - mirrors "UI and system design.md"
# =============================================================================
# How the design doc maps onto these classes:
#   ## X View          -> a key in VIEWS ("Manager", "Team leader", "Employee")
#   ### X section      -> Category.group: a non-clickable label in the sidebar
#   ##### **Item**     -> a Category: clickable; hover lists its pages, click opens them
#   bullet points      -> Sub: one page (= one tab in the tab island) each
#   "?" items          -> Sub(tentative=True): included, but marked "Proposed"


@dataclass
class Sub:
    name: str
    desc: str = ""              # one line under the page name in the hover menus
    tentative: bool = False     # a "?" item in the design doc


@dataclass
class Category:
    name: str
    icon: str
    group: str                  # the "###" section it sits under
    subs: list[Sub]
    view: str = ""              # filled in below


# Categories that appear in more than one view are built by functions, so each
# view gets its own object (each one records which view it belongs to).
def _dashboard(desc: str) -> Category:
    return Category("Dashboard", "dashboard", "Home", [Sub("Dashboard", desc)])


def _todo_list() -> Category:
    return Category("Todo list", "todo", "Home", [Sub("Todo list", "Your personal to-do list")])


def _knowledge_base() -> Category:
    return Category("Knowledge base", "book", "Home", [Sub("Knowledge base", "Guides, policies and how-tos")])


def _team_insights() -> Category:
    return Category("Team insights", "team", "Management", [
        Sub("Overview", "People, leader, resources, progress, projects, delivery and workload"),
        Sub("People", "Everyone in this team"),
        Sub("Leader", "Who leads this team"),
        Sub("Resources", "Tools, budget and equipment the team uses"),
        Sub("Progress", "Milestones and completion"),
        Sub("Assigned projects", "Projects this team is working on"),
        Sub("Task delivery", "Tasks delivered on time, early or late"),
        Sub("Workload", "How busy each person is"),
    ])


def _my_tasks() -> Category:
    return Category("My tasks", "check", "Tasks", [Sub("Assigned tasks", "Tasks assigned to you")])


VIEWS: dict[str, list[Category]] = {
    "Manager": [
        _dashboard("Overview of the company at a glance"),
        _todo_list(),
        _knowledge_base(),
        Category("Project insights", "insights", "Management", [
            Sub("Overview", "Teams, progress, allocation, resources and training needs"),
            Sub("Teams", "Teams working on this project"),
            Sub("Progress", "Milestones and completion"),
            Sub("Allocation", "Who is allocated to this project"),
            Sub("Resources", "Budget, tools and equipment"),
            Sub("Training needs", "Areas where training is needed"),
        ]),
        Category("Project allocation", "folder", "Management", [
            Sub("Projects", "Create and modify projects"),
            Sub("Team allocation", "Allocate teams to projects"),
        ]),
        _team_insights(),
        Category("Team management", "settings", "Management", [
            Sub("Create teams", "Set up a new team", tentative=True),
            Sub("Modify teams", "Change the members and details of a team", tentative=True),
            Sub("Assign leaders", "Choose who leads each team", tentative=True),
        ]),
    ],
    "Team leader": [
        _dashboard("Overview of your teams at a glance"),
        _todo_list(),
        _knowledge_base(),
        Category("Task board", "kanban", "Tasks", [
            Sub("Kanban board", "Your team's tasks by status"),
            Sub("Task creation", "Add new tasks to the board"),
            Sub("Task assignment", "Give tasks to team members"),
        ]),
        _my_tasks(),
        _team_insights(),
    ],
    "Employee": [
        _dashboard("Tasks to do at a glance"),
        _todo_list(),
        _knowledge_base(),
        Category("Task board", "kanban", "Tasks", [
            Sub("Kanban board", "Your team's tasks by status"),
            Sub("Task assignment", "Pick up or hand over tasks", tentative=True),
        ]),
        _my_tasks(),
    ],
}
for _view, _cats in VIEWS.items():
    for _cat in _cats:
        _cat.view = _view

# Prototypes 1-3 show the Manager view; prototype 4 can switch between all three.
CATEGORIES: list[Category] = VIEWS["Manager"]


# =============================================================================
# Icons (vector, painted directly - no image files needed)
# =============================================================================
def paint_icon(p: QPainter, name: str, rect: QRectF, color: QColor) -> None:
    """Draw a simple line icon. Icons are designed on a 24x24 grid, then scaled into `rect`."""
    p.save()
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24.0, rect.height() / 24.0)
    pen = QPen(color, 2.0)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if name == "dashboard":
        for x, y in ((3, 3), (13, 3), (3, 13), (13, 13)):
            p.drawRoundedRect(QRectF(x, y, 8, 8), 2, 2)
    elif name == "todo":  # checklist: three boxes + lines, first one ticked
        for y in (5, 12, 19):
            p.drawRoundedRect(QRectF(3, y - 2.5, 5, 5), 1.2, 1.2)
            p.drawLine(QPointF(11, y), QPointF(21, y))
    elif name == "book":
        p.drawRoundedRect(QRectF(4, 3, 16, 18), 2, 2)
        p.drawLine(QPointF(8, 3), QPointF(8, 21))  # spine
        p.drawLine(QPointF(11.5, 8), QPointF(16, 8))
        p.drawLine(QPointF(11.5, 12), QPointF(16, 12))
    elif name == "kanban":  # three columns of different heights
        for x, h in ((3, 12), (9.5, 18), (16, 8)):
            p.drawRoundedRect(QRectF(x, 3, 5, h), 1.5, 1.5)
    elif name == "check":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        path = QPainterPath(QPointF(8, 12.5))
        path.lineTo(11, 15.5)
        path.lineTo(16.5, 9.5)
        p.drawPath(path)
    elif name == "folder":
        path = QPainterPath(QPointF(3, 18))
        path.lineTo(3, 6)
        path.lineTo(9, 6)
        path.lineTo(11, 8.5)
        path.lineTo(21, 8.5)
        path.lineTo(21, 18)
        path.quadTo(21, 20, 19, 20)
        path.lineTo(5, 20)
        path.quadTo(3, 20, 3, 18)
        p.drawPath(path)
    elif name in ("sales", "insights"):
        path = QPainterPath(QPointF(3, 17))
        path.lineTo(9, 11)
        path.lineTo(13, 15)
        path.lineTo(21, 7)
        path.moveTo(15, 7)
        path.lineTo(21, 7)
        path.lineTo(21, 13)
        p.drawPath(path)
    elif name == "customers":
        p.drawEllipse(QPointF(12, 8), 4, 4)
        p.drawArc(QRectF(5, 14, 14, 14), 0, 180 * 16)  # Qt angles are in 1/16th of a degree
    elif name == "inventory":
        p.drawRoundedRect(QRectF(3, 8, 18, 13), 2, 2)
        path = QPainterPath(QPointF(4, 8))
        path.lineTo(6.5, 3)
        path.lineTo(17.5, 3)
        path.lineTo(20, 8)
        p.drawPath(path)
        p.drawLine(QPointF(10, 13), QPointF(14, 13))
    elif name == "finance":
        p.drawRoundedRect(QRectF(5, 3, 14, 18), 2, 2)
        for y in (8, 12, 16):
            p.drawLine(QPointF(9, y), QPointF(15, y))
    elif name == "team":
        p.drawEllipse(QPointF(9, 8), 3.5, 3.5)
        p.drawArc(QRectF(3, 14, 12, 12), 0, 180 * 16)
        p.drawEllipse(QPointF(17, 9), 2.5, 2.5)
        p.drawArc(QRectF(14, 14.5, 8, 8), 0, 150 * 16)
    elif name == "settings":
        for y, knob in ((6, 9), (12, 16), (18, 7)):
            p.drawLine(QPointF(4, y), QPointF(20, y))
        p.setBrush(QColor(C.SIDEBAR_BG))
        for y, knob in ((6, 9), (12, 16), (18, 7)):
            p.drawEllipse(QPointF(knob, y), 2.4, 2.4)
    p.restore()


# =============================================================================
# Sidebar pieces
# =============================================================================
class NavItem(QAbstractButton):
    """One custom-painted row in the dark sidebar.

    Subclassing QAbstractButton (rather than QWidget) means we get clicked(),
    keyboard focus, checkable state etc. for free - we only supply the drawing.

    level 0 = category row (icon, label, optional badge + chevron)
    level 1 = sub-page row (indented, sits next to a vertical guide line)
    """

    GUIDE_X = 29  # x of the vertical guide line, lines up with the centre of the icon

    def __init__(self, text: str, icon: str | None = None, level: int = 0, has_children: bool = False,
                 badge: str = "", hover_follows_mouse: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self.level = level
        self.has_children = has_children
        self.badge = badge
        # prototype 3 wants the highlight to follow the *open flyout*, not the raw mouse
        self.hover_follows_mouse = hover_follows_mouse
        self._active = False        # this row is the current page / category
        self._child_active = False  # one of this row's children is the current page
        self._highlighted = False   # externally forced hover look
        self._hovered = False
        self._chevron_angle = 0.0

        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38 if level == 0 else 32)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._font = font(13, QFont.Weight.Medium if level == 0 else QFont.Weight.Normal)
        self._badge_font = font(11, QFont.Weight.DemiBold)

    def sizeHint(self) -> QSize:
        return QSize(200, self.height())

    # --- state setters ---------------------------------------------------------
    def set_active(self, on: bool) -> None:
        self._active = on
        self.update()  # schedule a repaint (never call paintEvent directly)

    def set_child_active(self, on: bool) -> None:
        self._child_active = on
        self.update()

    def set_highlighted(self, on: bool) -> None:
        self._highlighted = on
        self.update()

    # --- an animatable Qt property --------------------------------------------
    def _get_chevron_angle(self) -> float:
        return self._chevron_angle

    def _set_chevron_angle(self, value: float) -> None:
        self._chevron_angle = value
        self.update()

    # Declaring it as a Property is what makes QPropertyAnimation(self, b"chevronAngle") work
    chevronAngle = Property(float, _get_chevron_angle, _set_chevron_angle)

    # --- events ----------------------------------------------------------------
    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        hover = self._highlighted or (self.hover_follows_mouse and self._hovered)
        bright = self._active or self._child_active or hover
        text_col = QColor(C.SIDEBAR_TEXT_HI if bright else C.SIDEBAR_TEXT)
        p.setPen(Qt.NoPen)

        if self.level == 0:
            bg = C.SIDEBAR_ACTIVE if self._active else (C.SIDEBAR_HOVER if hover else None)
            if bg:
                p.setBrush(QColor(bg))
                p.drawRoundedRect(QRectF(8, 2, w - 16, h - 4), 8, 8)
            if self._active:  # accent bar hugging the left edge
                p.setBrush(QColor(C.ACCENT))
                p.drawRoundedRect(QRectF(0, h / 2 - 9, 3, 18), 1.5, 1.5)

            if self.icon_name:
                icon_col = QColor(C.ACCENT_LIGHT) if (self._active or self._child_active) else text_col
                paint_icon(p, self.icon_name, QRectF(20, h / 2 - 9, 18, 18), icon_col)

            right = w - 18
            if self.has_children:
                self._paint_chevron(p, QPointF(right - 3, h / 2), text_col)
                right -= 18
            if self.badge:
                fm = QFontMetrics(self._badge_font)
                bw = fm.horizontalAdvance(self.badge) + 12
                badge_rect = QRectF(right - bw, h / 2 - 9, bw, 18)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(C.ACCENT) if self._active else QColor("#262a33"))
                p.drawRoundedRect(badge_rect, 9, 9)
                p.setFont(self._badge_font)
                p.setPen(QColor("white") if self._active else QColor("#c4c8d0"))
                p.drawText(badge_rect, Qt.AlignCenter, self.badge)
                right -= bw + 8
            text_rect = QRectF(48, 0, right - 48, h)
        else:
            pill = QRectF(40, 1, w - 48, h - 2)
            bg = C.SIDEBAR_ACTIVE if self._active else (C.SIDEBAR_HOVER if hover else None)
            if bg:
                p.setBrush(QColor(bg))
                p.drawRoundedRect(pill, 7, 7)
            if self._active:  # light up this row's slice of the guide line
                p.setBrush(QColor(C.ACCENT))
                p.drawRoundedRect(QRectF(self.GUIDE_X - 1, 6, 2, h - 12), 1, 1)
            text_rect = QRectF(pill.left() + 12, 0, pill.width() - 20, h)

        p.setFont(self._font)
        p.setPen(text_col)
        elided = QFontMetrics(self._font).elidedText(self.text(), Qt.ElideRight, int(text_rect.width()))
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, elided)

    def _paint_chevron(self, p: QPainter, centre: QPointF, color: QColor) -> None:
        p.save()
        p.translate(centre)
        p.rotate(self._chevron_angle)  # 0 = pointing right, 90 = pointing down
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath(QPointF(-2, -4))
        path.lineTo(2, 0)
        path.lineTo(-2, 4)
        p.drawPath(path)
        p.restore()


class BrandMark(QWidget):
    """The little gradient logo square in the sidebar header."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 30, 30)
        grad.setColorAt(0, QColor("#8b87ff"))
        grad.setColorAt(1, QColor("#5a4fe0"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, 30, 30), 8, 8)
        pen = QPen(QColor("white"), 2.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath(QPointF(8, 20))
        path.lineTo(8, 10)
        path.lineTo(15, 16)
        path.lineTo(22, 10)
        path.lineTo(22, 20)
        p.drawPath(path)


class Avatar(QWidget):
    def __init__(self, initials: str, size: int = 32, parent=None):
        super().__init__(parent)
        self.initials = initials
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2b2f3a"))
        p.drawEllipse(self.rect())
        p.setPen(QColor("#d7d9e0"))
        p.setFont(font(12, QFont.Weight.DemiBold))
        p.drawText(self.rect(), Qt.AlignCenter, self.initials)


class Sidebar(QWidget):
    """Dark sidebar shell: brand header, a body you add rows to, and a user footer.

    `scrollable=True` puts the body in a QScrollArea - prototype 2 needs this
    because expanding several accordions can make the list taller than the window.
    """

    def __init__(self, scrollable: bool = False, width: int = 252, parent=None):
        super().__init__(parent)
        styled(self, "sidebar")
        self.setFixedWidth(width)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 18, 0, 14)
        outer.setSpacing(0)

        # header
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 18, 0)
        brand.setSpacing(10)
        brand.addWidget(BrandMark())
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("Meridian")
        title.setFont(font(15, QFont.Weight.DemiBold))
        subtitle = QLabel("Operations suite")
        subtitle.setProperty("muted", True)
        subtitle.setFont(font(11))
        names.addWidget(title)
        names.addWidget(subtitle)
        brand.addLayout(names)
        brand.addStretch()
        outer.addLayout(brand)
        outer.addSpacing(16)
        self._header_slot = outer.count()  # set_header_widget() inserts here, under the logo

        # body
        self.body = styled(QWidget(), "sidebarBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 8)
        self.body_layout.setSpacing(2)
        self.body_layout.addStretch(1)  # rows get inserted *above* this, keeping them top-aligned
        if scrollable:
            scroll = QScrollArea()
            scroll.setObjectName("sidebarScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(self.body)
            outer.addWidget(scroll, 1)
        else:
            outer.addWidget(self.body, 1)

        # footer
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        outer.addWidget(divider)
        outer.addSpacing(12)
        user = QHBoxLayout()
        user.setContentsMargins(18, 0, 18, 0)
        user.setSpacing(10)
        user.addWidget(Avatar("AK"))
        who = QVBoxLayout()
        who.setSpacing(0)
        name = QLabel("Alex Kim")
        name.setFont(font(13, QFont.Weight.Medium))
        mail = QLabel("alex@meridian.io")
        mail.setProperty("muted", True)
        mail.setFont(font(11))
        who.addWidget(name)
        who.addWidget(mail)
        user.addLayout(who)
        user.addStretch()
        outer.addLayout(user)

    def add_widget(self, widget: QWidget) -> None:
        self.body_layout.insertWidget(self.body_layout.count() - 1, widget)

    def add_section(self, text: str) -> None:
        """A non-clickable section divider: a thin horizontal rule (except first) + a small label."""
        first = self.body_layout.count() == 1  # only the trailing stretch so far
        if not first:
            rule = QFrame()
            rule.setObjectName("divider")
            rule.setFixedHeight(1)
            wrap = QWidget()
            wrap_row = QHBoxLayout(wrap)
            wrap_row.setContentsMargins(20, 12, 20, 0)
            wrap_row.addWidget(rule)
            self.add_widget(wrap)
        label = QLabel(text.upper())
        label.setObjectName("sectionLabel")
        f = font(11, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)  # QSS has no letter-spacing, so use QFont
        label.setFont(f)
        label.setContentsMargins(20, 4 if first else 12, 0, 6)
        self.add_widget(label)

    def set_header_widget(self, widget: QWidget) -> None:
        """Put a widget (e.g. a view switcher) between the logo and the navigation rows."""
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(12, 0, 12, 14)
        row.addWidget(widget)
        self.layout().insertWidget(self._header_slot, wrap)

    def clear_items(self) -> None:
        """Remove every row and section label (used when switching views)."""
        while self.body_layout.count() > 1:  # keep the trailing stretch
            widget = self.body_layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()


class TopBar(QFrame):
    """White bar above the content: breadcrumb | optional centre widget | extras + search.

    The centre widget is deliberately NOT in the layout. Anything inside a layout
    contributes its minimum width upwards, all the way to the window - a wide
    centre widget would force the whole window wider. Instead we place it by hand
    (_place_center): centred in the bar, and only as wide as the space left
    between the breadcrumb and the search box. The centre widget then decides for
    itself how to cope with less room than it wanted (the tab island folds tabs
    into a "More" menu).
    """

    CENTER_GAP = 24  # min px between the centre widget and its neighbours

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topbar")
        self.setFixedHeight(60)
        row = QHBoxLayout(self)
        row.setContentsMargins(32, 0, 32, 0)
        row.setSpacing(16)
        self._center = None

        self.crumb = QLabel()
        self.crumb.setTextFormat(Qt.RichText)
        row.addWidget(self.crumb)
        row.addStretch(1)

        self._right = QHBoxLayout()
        self._right.setSpacing(16)
        self.extras = QHBoxLayout()
        self.extras.setSpacing(16)
        self._right.addLayout(self.extras)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search…            ⌘K")
        self.search.setFixedWidth(240)
        self._right.addWidget(self.search)
        row.addLayout(self._right)

    def add_widget(self, widget: QWidget) -> None:
        self.extras.addWidget(widget)

    def set_center(self, widget: QWidget) -> None:
        self._center = widget
        widget.setParent(self)
        widget.show()
        if hasattr(widget, "preferredWidthChanged"):  # optional: lets it ask for an immediate re-place
            widget.preferredWidthChanged.connect(self._place_center)
        self._place_center()

    def _place_center(self) -> None:
        w = self._center
        if w is None:
            return
        m = self.layout().contentsMargins()
        # reserve the same width on both sides (the larger of the two) so it stays centred
        left_need = m.left() + self.crumb.sizeHint().width()
        right_need = m.right() + self._right.sizeHint().width()
        side = max(left_need, right_need) + self.CENTER_GAP
        width = max(0, min(w.sizeHint().width(), self.width() - 2 * side))
        if hasattr(w, "width_for"):  # optional hook: let the widget shrink-wrap to what it shows
            width = min(width, w.width_for(width))
        height = w.sizeHint().height()
        w.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_center()

    def event(self, e):
        # LayoutRequest arrives whenever a child's size hint changes - e.g. the
        # breadcrumb text changed, or the centre widget got a new set of tabs.
        result = super().event(e)
        if e.type() == QEvent.LayoutRequest:
            self._place_center()
        return result

    def set_crumb(self, *parts: str) -> None:
        sep = f'<span style="color:{C.FAINT}">&nbsp;&nbsp;/&nbsp;&nbsp;</span>'
        head = [f'<span style="color:{C.MUTED}">{x}</span>' for x in parts[:-1]]
        tail = f'<span style="color:{C.TEXT}; font-weight:600">{parts[-1]}</span>'
        self.crumb.setText(sep.join(head + [tail]))


# =============================================================================
# Page content widgets
# =============================================================================
PROPOSED_TIP = 'Marked "?" in the design doc - not confirmed yet'


def proposed_pill() -> QLabel:
    """Small amber "Proposed" tag for pages that were a "?" in the design doc."""
    pill = QLabel("Proposed")
    pill.setObjectName("proposed")
    pill.setToolTip(PROPOSED_TIP)
    return pill


def crumb_parts(cat: Category, sub: Sub) -> tuple:
    """Breadcrumb for a page: "Category / Page", or just "Category" when it only has one page."""
    return (cat.name,) if len(cat.subs) == 1 else (cat.name, sub.name)


class PageView(QWidget):
    """A placeholder page: the category ("section") it belongs to and its title.

    Single-page categories just show the category name as the title.
    """

    def __init__(self, cat: Category, sub: Sub):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground, True)
        col = QVBoxLayout(self)
        col.setContentsMargins(32, 28, 32, 32)
        col.setSpacing(6)
        if len(cat.subs) > 1:
            section = QLabel(cat.name.upper())
            section.setObjectName("pageSection")
            col.addWidget(section)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title = QLabel(sub.name)
        title.setObjectName("pageTitle")
        title_row.addWidget(title)
        if sub.tentative:
            title_row.addWidget(proposed_pill(), 0, Qt.AlignVCenter)
        title_row.addStretch(1)
        col.addLayout(title_row)
        col.addStretch(1)


def fade_in(widget: QWidget, duration: int = 200) -> None:
    """Fade a widget from transparent to opaque using a temporary opacity effect."""
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    # graphics effects make every repaint slower, so remove it once we're done
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    anim.start(QAbstractAnimation.DeleteWhenStopped)


class PageStack(QStackedWidget):
    """A QStackedWidget that builds pages on first visit and caches them afterwards."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages: dict[tuple[str, str, str], QWidget] = {}

    def show_page(self, cat: Category, sub: Sub) -> None:
        # the view is part of the key: "Dashboard / Overview" differs per role
        key = (cat.view, cat.name, sub.name)
        if key not in self._pages:
            self._pages[key] = PageView(cat, sub)
            self.addWidget(self._pages[key])
        page = self._pages[key]
        if self.currentWidget() is not page:
            self.setCurrentWidget(page)
            fade_in(page)
