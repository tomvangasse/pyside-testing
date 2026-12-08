"""
Prototype 3 - Hover flyout menus with a "safe triangle".

Hover a category and a menu of its sub-pages flies out to the right.

THE PROBLEM: the flyout for "Sales" might extend down past "Customers" and
"Inventory". To reach its lower items you move the mouse diagonally down-right
and you cross over those other categories on the way. A naive hover menu
would switch to their flyouts and the one you wanted disappears.

THE FIX (popularised by Amazon's mega-menu, a.k.a. "menu aim"):
  Draw an invisible triangle from the cursor (the "apex") to the two left
  corners of the open flyout. While the cursor stays inside that triangle,
  the user is clearly heading *towards* the flyout, so we ignore whatever
  category they happen to pass over. Leave the triangle (e.g. by moving
  straight down) and we switch immediately, so normal browsing stays snappy.

  Two timers stop it feeling sticky:
    * stall timer - if the cursor stops moving inside the triangle without
      reaching the flyout, the user changed their mind: switch to whatever
      row is under the cursor.
    * close timer - if the cursor leaves everything, close after a short
      grace period (so a tiny overshoot doesn't slam the menu shut).

  Clicking a category navigates straight to it and dismisses the flyout. The
  triangle at that moment is frozen into a "suppression zone" (triangle + the
  clicked row): the flyout stays away until the cursor leaves that zone, so it
  doesn't instantly pop back while you're still sitting on what you clicked.

Tick "Show safe triangle" in the top bar to SEE the triangle: indigo when
idle, green while it is actively protecting the flyout, amber while a click
is suppressing the flyout.

Qt techniques used:
  * An application-wide event filter sees every mouse move, whichever widget
    is under the cursor. We need that because the path from sidebar -> flyout
    crosses several unrelated widgets.
  * The flyout and the debug overlay are free-floating child widgets (not in
    a layout) positioned by hand and raised above everything else. A real
    Qt.Popup window would grab the mouse, which breaks hover behaviour.

Run:  .venv/bin/python nav_prototypes/nav3_hover_flyout.py
"""
import sys

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
    QSize, QSizeF, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QCheckBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
    QLabel, QMainWindow, QVBoxLayout, QWidget,
)

from common import C, CATEGORIES, NavItem, PageStack, PROPOSED_TIP, Sidebar, TopBar, apply_theme, crumb_parts, font, styled

STALL_MS = 280       # cursor parked inside the triangle this long -> user changed their mind
CLOSE_MS = 240       # grace period before closing once the cursor is outside everything
SLACK = 12           # px added above/below the flyout edge so the triangle is a little forgiving
APEX_BACKOFF = 4     # px the apex is pushed left, so the current cursor point is safely inside
FLYOUT_GAP = 8       # px between sidebar edge and flyout
FLYOUT_WIDTH = 296

FLYOUT_QSS = """
QFrame#flyout { background: @CARD; border: 1px solid @BORDER; border-radius: 12px; }
QLabel#flyoutTitle { font-size: 13px; font-weight: 600; color: @TEXT; }
"""


# =============================================================================
# Geometry helpers
# =============================================================================
def point_in_triangle(p: QPointF, a: QPointF, b: QPointF, c: QPointF) -> bool:
    """Is p inside triangle abc?

    The 2D cross product (b - a) x (p - a) is positive if p is to one side of
    the line a->b and negative on the other. If p is on the same side of all
    three edges it must be inside. Points exactly on an edge count as inside.
    """
    def side(o: QPointF, u: QPointF, v: QPointF) -> float:
        return (u.x() - o.x()) * (v.y() - o.y()) - (u.y() - o.y()) * (v.x() - o.x())

    d1, d2, d3 = side(a, b, p), side(b, c, p), side(c, a, p)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def global_rect(widget: QWidget) -> QRectF:
    """A widget's rectangle in screen coordinates (mouse events give us screen coordinates too)."""
    return QRectF(QPointF(widget.mapToGlobal(QPoint(0, 0))), QSizeF(widget.size()))


# =============================================================================
# The flyout menu
# =============================================================================
class FlyoutItem(QAbstractButton):
    def __init__(self, title: str, desc: str, active: bool, tentative: bool = False, parent=None):
        super().__init__(parent)
        self.setText(title)
        self.desc = desc
        self.active = active
        self.tentative = tentative  # a "?" page in the design doc -> "Proposed" tag
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(54)
        self._title_font = font(13, QFont.Weight.Medium)
        self._desc_font = font(12)
        self._tag_font = font(10, QFont.Weight.DemiBold)
        if tentative:
            self.setToolTip(PROPOSED_TIP)

    def sizeHint(self) -> QSize:
        return QSize(FLYOUT_WIDTH - 16, 54)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if self.active or self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C.ACCENT_SOFT if self.active else "#f3f4f6"))
            p.drawRoundedRect(r, 8, 8)
        if self.active:
            p.setBrush(QColor(C.ACCENT))
            p.drawEllipse(QPointF(r.right() - 16, r.center().y()), 3.5, 3.5)
        width = int(r.width() - 44)
        p.setFont(self._title_font)
        p.setPen(QColor(C.ACCENT if self.active else C.TEXT))
        p.drawText(QRectF(12, 9, width, 18), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        if self.tentative:  # amber "Proposed" tag right after the title
            x = 12 + QFontMetrics(self._title_font).horizontalAdvance(self.text()) + 8
            tag = QRectF(x, 10, QFontMetrics(self._tag_font).horizontalAdvance("Proposed") + 14, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#fdf3e1"))
            p.drawRoundedRect(tag, 8, 8)
            p.setFont(self._tag_font)
            p.setPen(QColor("#b45309"))
            p.drawText(tag, Qt.AlignCenter, "Proposed")
        p.setFont(self._desc_font)
        p.setPen(QColor(C.MUTED))
        desc = QFontMetrics(self._desc_font).elidedText(self.desc, Qt.ElideRight, width)
        p.drawText(QRectF(12, 28, width, 18), Qt.AlignLeft | Qt.AlignVCenter, desc)


class Flyout(QFrame):
    subClicked = Signal(int)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("flyout")
        self.setFixedWidth(FLYOUT_WIDTH)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(17, 24, 39, 45))
        self.setGraphicsEffect(shadow)

        col = QVBoxLayout(self)
        col.setContentsMargins(8, 10, 8, 8)
        col.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(12, 4, 12, 8)
        self.title = QLabel()
        self.title.setObjectName("flyoutTitle")
        self.count = QLabel()
        self.count.setProperty("muted", True)
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.count)
        col.addLayout(head)
        self.items = QVBoxLayout()
        self.items.setSpacing(2)
        col.addLayout(self.items)
        self.hide()

    def set_category(self, cat, active_sub: int) -> None:
        while self.items.count():
            old = self.items.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        for j, sub in enumerate(cat.subs):
            item = FlyoutItem(sub.name, sub.desc, j == active_sub, sub.tentative)
            item.clicked.connect(lambda _checked=False, j=j: self.subClicked.emit(j))
            self.items.addWidget(item)
            # Gotcha: a child added to an ALREADY VISIBLE parent stays hidden until the
            # next event-loop pass, and layouts ignore hidden widgets. We need the new
            # size right now (to position the flyout), so show it explicitly.
            item.show()
        self.title.setText(cat.name)
        self.count.setText(f"{len(cat.subs)} pages")
        self.resize(self.sizeHint())


# =============================================================================
# Debug overlay that draws the triangle
# =============================================================================
class TriangleOverlay(QWidget):
    """Transparent full-window layer that paints the safe triangle for demo purposes."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)  # clicks/hover go straight through
        self.enabled = True
        self.triangle = None  # list of 3 global QPointF, or None
        self.mode = "idle"    # "idle" | "protecting" | "suppressed"

    MODE_COLORS = {"idle": C.ACCENT, "protecting": "#10b981", "suppressed": "#f59e0b"}

    def set_state(self, triangle, mode: str) -> None:
        self.triangle = triangle
        self.mode = mode
        self.update()

    def paintEvent(self, event):
        if not self.enabled or not self.triangle:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pts = [self.mapFromGlobal(pt) for pt in self.triangle]
        base = QColor(self.MODE_COLORS[self.mode])
        fill = QColor(base)
        fill.setAlpha(40)
        pen = QPen(base, 1.2, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(fill)
        p.drawPolygon(QPolygonF(pts))
        p.setPen(Qt.NoPen)
        p.setBrush(base)
        p.drawEllipse(pts[0], 3.5, 3.5)  # the apex


# =============================================================================
# The safe-triangle logic
# =============================================================================
class SafeTriangleController(QObject):
    """Decides which flyout (if any) should be open, based purely on mouse position.

    Kept separate from the widgets so the logic can be read (and tested) on its
    own: feed it positions via handle_move() and it calls window.show_flyout()
    / window.hide_flyout().
    """

    def __init__(self, window: "FlyoutWindow"):
        super().__init__(window)
        self.win = window
        self.active = None    # index of the category whose flyout is open
        self.apex = None      # QPointF (global): last cursor position on the active row
        self._last_pos = None
        # After a click: (clicked row rect, frozen triangle or None). While the cursor
        # stays inside either shape, no flyout may open. None = not suppressing.
        self.suppress = None

        self.stall_timer = QTimer(self)
        self.stall_timer.setSingleShot(True)
        self.stall_timer.setInterval(STALL_MS)
        self.stall_timer.timeout.connect(self._on_stall)

        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.setInterval(CLOSE_MS)
        self.close_timer.timeout.connect(self._on_close_timeout)

        # Application-wide filter: we get to peek at every event before its widget does.
        QApplication.instance().installEventFilter(self)

    # ---- event plumbing -------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:
        etype = event.type()
        if etype == QEvent.MouseMove:
            pos = event.globalPosition()
            # One physical move is delivered to several objects (window, widget, parents),
            # and an app-level filter sees every delivery. De-duplicate by position.
            if pos != self._last_pos:
                self._last_pos = QPointF(pos)
                self.handle_move(pos)
        elif etype == QEvent.Leave and obj is self.win and self.active is not None:
            self.close_timer.start()  # cursor left the whole window
        return False  # never swallow the event, we're only observing

    # ---- the core decision ------------------------------------------------------
    def handle_move(self, pos: QPointF) -> None:
        pos = QPointF(pos)

        if self.suppress is not None:
            if self._in_suppress_zone(pos):
                return  # still near what was just clicked: keep the flyout away
            self.suppress = None  # left the zone -> back to normal hover behaviour
            self._refresh_overlay("idle")

        hovered = self.win.category_at(pos)

        if self.active is None:
            if hovered is not None:
                self.open(hovered, pos)
            return

        if self.win.flyout_global_rect().contains(pos):
            self._stop_timers()  # made it to the flyout - mission accomplished
            self._refresh_overlay("idle")
            return

        if hovered == self.active:
            self.apex = pos  # still on the active row: the triangle follows the cursor
            self._stop_timers()
            self._refresh_overlay("idle")
            return

        if self._in_triangle(pos):
            # Heading for the flyout: ignore whatever row we're crossing.
            # (Re)start the stall timer - it only fires if the cursor stops here.
            self.close_timer.stop()
            self.stall_timer.start()
            self._refresh_overlay("protecting")
            return

        # Outside the safe zone: behave like a normal hover menu.
        self.stall_timer.stop()
        if hovered is not None:
            self.open(hovered, pos)
        elif not self.close_timer.isActive():
            self.close_timer.start()
        self._refresh_overlay("idle")

    def dismiss_after_click(self, index: int) -> None:
        """A category row was clicked: close the flyout and freeze a suppression zone.

        The zone is the current triangle (apex = where the click happened) plus the
        clicked row itself - without the row, nudging the mouse left along the row
        you just clicked would immediately pop the flyout back open.
        """
        frozen = self.triangle()  # grab it before close() clears the flyout geometry
        self.close()
        self.suppress = (global_rect(self.win.nav_items[index]), frozen)
        self._refresh_overlay("suppressed")

    def _in_suppress_zone(self, pos: QPointF) -> bool:
        row, tri = self.suppress
        return row.contains(pos) or (tri is not None and point_in_triangle(pos, *tri))

    def triangle(self):
        """The three corners (global coords): apex, flyout top-left, flyout bottom-left."""
        if self.active is None or self.apex is None:
            return None
        r = self.win.flyout_global_rect()
        return [QPointF(self.apex.x() - APEX_BACKOFF, self.apex.y()),
                QPointF(r.left(), r.top() - SLACK),
                QPointF(r.left(), r.bottom() + SLACK)]

    def _in_triangle(self, pos: QPointF) -> bool:
        tri = self.triangle()
        return tri is not None and point_in_triangle(pos, *tri)

    # ---- timers -------------------------------------------------------------------
    def _cursor_pos(self) -> QPointF:
        return QPointF(QCursor.pos())

    def _on_stall(self) -> None:
        pos = self._cursor_pos()
        if self.active is None or self.win.flyout_global_rect().contains(pos):
            return
        hovered = self.win.category_at(pos)
        if hovered is not None and hovered != self.active:
            self.open(hovered, pos)

    def _on_close_timeout(self) -> None:
        pos = self._cursor_pos()
        if self.active is None:
            return
        if (self.win.flyout_global_rect().contains(pos)
                or self.win.category_at(pos) is not None or self._in_triangle(pos)):
            return  # came back in time
        self.close()

    def _stop_timers(self) -> None:
        self.stall_timer.stop()
        self.close_timer.stop()

    # ---- actions ------------------------------------------------------------------
    def open(self, index: int, pos: QPointF) -> None:
        self._stop_timers()
        self.active = index
        self.apex = QPointF(pos)
        self.win.show_flyout(index)
        self._refresh_overlay("idle")

    def close(self) -> None:
        self._stop_timers()
        self.active = None
        self.apex = None
        self.win.hide_flyout()
        self._refresh_overlay("idle")

    def _refresh_overlay(self, mode: str) -> None:
        if self.suppress is not None:
            self.win.overlay.set_state(self.suppress[1], "suppressed")
        else:
            self.win.overlay.set_state(self.triangle(), mode)


# =============================================================================
# Window
# =============================================================================
class Root(QWidget):
    """Central widget that keeps the overlay stretched over the whole window."""

    def __init__(self):
        super().__init__()
        self.overlay = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.overlay:
            self.overlay.setGeometry(self.rect())


class FlyoutWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Navigation prototype 3 - Hover flyout (safe triangle)")
        self.resize(1320, 820)
        self.current_cat = 0
        self.current_sub = 0
        self.last_sub: dict = {}
        self.flyout_target = None  # QRect (root coords) where the flyout is/will be

        self.root = Root()
        self.setCentralWidget(self.root)
        layout = QHBoxLayout(self.root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.nav_items = []
        group = None
        for i, cat in enumerate(CATEGORIES):
            if cat.group != group:
                self.sidebar.add_section(cat.group)
                group = cat.group
            item = NavItem(cat.name, cat.icon, hover_follows_mouse=False)
            item.clicked.connect(lambda _checked=False, i=i: self._on_category_clicked(i))
            self.sidebar.add_widget(item)
            self.nav_items.append(item)

        content = styled(QWidget(), "content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.topbar = TopBar()
        self.show_triangle = QCheckBox("Show safe triangle")
        self.show_triangle.setChecked(True)
        self.show_triangle.toggled.connect(self._on_debug_toggled)
        self.topbar.add_widget(self.show_triangle)
        col.addWidget(self.topbar)
        self.pages = PageStack()
        col.addWidget(self.pages, 1)

        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)

        # floating layers: created last + raised, so they sit above everything
        self.flyout = Flyout(self.root)
        self.flyout.subClicked.connect(self._on_flyout_clicked)
        self.flyout_anim = QPropertyAnimation(self.flyout, b"pos", self)
        self.flyout_anim.setDuration(170)
        self.flyout_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.overlay = TriangleOverlay(self.root)
        self.root.overlay = self.overlay

        self.controller = SafeTriangleController(self)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.controller.close)
        self.go_to(0, 0)

    # ---- queries used by the controller --------------------------------------
    def category_at(self, global_pos: QPointF):
        for i, item in enumerate(self.nav_items):
            if global_rect(item).contains(global_pos):
                return i
        return None

    def flyout_global_rect(self) -> QRectF:
        if self.flyout_target is None:
            return QRectF()
        # use the *target* geometry, not the mid-animation one, so the triangle doesn't wobble
        return QRectF(QPointF(self.root.mapToGlobal(self.flyout_target.topLeft())),
                      QSizeF(self.flyout_target.size()))

    # ---- flyout show / hide ---------------------------------------------------
    def show_flyout(self, index: int) -> None:
        cat = CATEGORIES[index]
        self.flyout.set_category(cat, self.current_sub if index == self.current_cat else -1)
        size = self.flyout.size()
        item_top = self.nav_items[index].mapTo(self.root, QPoint(0, 0)).y()
        x = self.sidebar.width() + FLYOUT_GAP
        y = max(12, min(item_top - 10, self.root.height() - size.height() - 12))
        target = QPoint(x, y)
        self.flyout_target = QRect(target, size)

        start = self.flyout.pos() if self.flyout.isVisible() else target - QPoint(10, 0)
        self.flyout_anim.stop()
        self.flyout.move(start)
        self.flyout.show()
        self.flyout.raise_()
        self.overlay.raise_()
        self.flyout_anim.setStartValue(start)
        self.flyout_anim.setEndValue(target)
        self.flyout_anim.start()
        for i, item in enumerate(self.nav_items):
            item.set_highlighted(i == index)

    def hide_flyout(self) -> None:
        self.flyout_anim.stop()
        self.flyout.hide()
        self.flyout_target = None
        for item in self.nav_items:
            item.set_highlighted(False)

    # ---- navigation -----------------------------------------------------------
    def go_to(self, cat_index: int, sub_index: int) -> None:
        self.current_cat, self.current_sub = cat_index, sub_index
        self.last_sub[cat_index] = sub_index
        for i, item in enumerate(self.nav_items):
            item.set_active(i == cat_index)
        cat = CATEGORIES[cat_index]
        sub = cat.subs[sub_index]
        self.topbar.set_crumb(*crumb_parts(cat, sub))
        self.pages.show_page(cat, sub)

    def _on_category_clicked(self, index: int) -> None:
        self.go_to(index, self.last_sub.get(index, 0))
        self.controller.dismiss_after_click(index)

    def _on_flyout_clicked(self, sub_index: int) -> None:
        if self.controller.active is not None:
            self.go_to(self.controller.active, sub_index)
        self.controller.close()

    def _on_debug_toggled(self, on: bool) -> None:
        self.overlay.enabled = on
        self.overlay.update()


def main():
    app = QApplication(sys.argv)
    apply_theme(app, FLYOUT_QSS)
    window = FlyoutWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
