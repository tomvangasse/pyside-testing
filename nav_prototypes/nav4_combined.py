"""
Prototype 4 - Tab island + hover flyout, combined, with the three role views
from "UI and system design.md".

  * Sidebar categories open a flyout of their pages on hover (with the safe
    triangle from prototype 3), and the top bar shows the current category's
    pages as a tab island (from prototype 1). Both stay in sync.
  * HOVER INTENT: the first flyout only appears after you rest on a category for
    OPEN_DELAY_MS. Sweeping the mouse across the sidebar on the way somewhere
    else therefore doesn't flash menus at you.
  * Once a flyout IS open, moving onto another category switches instantly - the
    user has shown they're browsing menus, so making them wait again would feel
    sluggish. (When the flyout closes, the delay applies again.)
  * VIEWS: the switcher under the logo flips between the Manager, Team leader and
    Employee navigation. Section labels (Home / Tasks / Management) divide the
    sidebar and aren't clickable.
  * Categories with a single page (Dashboard, Todo list, Knowledge base, My tasks)
    have nothing to choose between, so they just open their page: no flyout and
    no tab island.
  * Press ⌘D to show/hide the safe-triangle debug overlay.

Nothing is copied from the other prototypes - TabIsland, Flyout, the overlay and
the safe-triangle controller are imported and reused. The open delay is added by
subclassing the controller: a small, focused extension instead of a second copy
of the triangle logic.

Run:  .venv/bin/python nav_prototypes/nav4_combined.py
"""
import sys

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, QSizeF, Qt, QTimer,
)
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QHBoxLayout, QMainWindow, QMenu, QVBoxLayout, QWidget,
)

from common import C, NavItem, PageStack, Sidebar, TopBar, VIEWS, apply_theme, crumb_parts, font, styled
from nav1_tab_island import ISLAND_QSS, TabIsland
from nav3_hover_flyout import (
    FLYOUT_GAP, FLYOUT_QSS, Flyout, Root, SafeTriangleController, TriangleOverlay, global_rect,
)

OPEN_DELAY_MS = 300  # how long to rest on a category before its first flyout appears


class HoverIntentController(SafeTriangleController):
    """Prototype 3's controller, plus a delay before the *first* flyout opens.

    State machine:
      closed --(rest on a row for OPEN_DELAY_MS)--> open
      open   --(move onto another row, outside the triangle)--> open (new row, instantly)
      open   --(leave everything / click)--> closed   (delay applies again)
    """

    def __init__(self, window):
        super().__init__(window)
        self.pending = None  # row we're waiting to open
        self.intent_timer = QTimer(self)
        self.intent_timer.setSingleShot(True)
        self.intent_timer.setInterval(OPEN_DELAY_MS)
        self.intent_timer.timeout.connect(self._on_intent)

    def handle_move(self, pos: QPointF) -> None:
        pos = QPointF(pos)
        if self.suppress is not None:  # a click recently dismissed the flyout
            if self._in_suppress_zone(pos):
                return
            self.suppress = None
            self._refresh_overlay("idle")

        if self.active is None:
            # Nothing open yet: wait for the cursor to settle on a row.
            hovered = self.win.category_at(pos)
            if hovered is None:
                self._cancel_intent()
            elif hovered != self.pending:
                # Moved onto a new row: restart the countdown for that row. Moving
                # around *within* the same row doesn't restart it.
                self.pending = hovered
                self.win.set_hover_row(hovered)
                self.intent_timer.start()
            return

        # A flyout is open: the parent class switches instantly + applies the triangle.
        super().handle_move(pos)

    def _on_intent(self) -> None:
        pos = self._cursor_pos()
        if (self.pending is not None and self.active is None and self.suppress is None
                and self.win.category_at(pos) == self.pending):
            self.open(self.pending, pos)
        else:
            self._cancel_intent()

    def _cancel_intent(self) -> None:
        self.intent_timer.stop()
        if self.pending is not None:
            self.pending = None
            self.win.set_hover_row(None)

    def open(self, index: int, pos: QPointF) -> None:
        self.intent_timer.stop()
        self.pending = None
        super().open(index, pos)

    def close(self) -> None:
        self._cancel_intent()
        super().close()

    def reset(self) -> None:
        """Forget everything (used when the sidebar is rebuilt for another view)."""
        self.close()
        self.suppress = None
        self._refresh_overlay("idle")


class ViewSwitcher(QAbstractButton):
    """The "VIEW / Manager ▾" button under the logo. Custom painted to match the sidebar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(46)
        self._hover = False
        self._caption_font = font(10, QFont.Weight.DemiBold)
        self._caption_font.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        self._value_font = font(13, QFont.Weight.Medium)

    def sizeHint(self) -> QSize:
        return QSize(200, 46)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor("#262a33"), 1))
        p.setBrush(QColor(C.SIDEBAR_ACTIVE if self._hover else C.SIDEBAR_HOVER))
        p.drawRoundedRect(r, 9, 9)
        p.setFont(self._caption_font)
        p.setPen(QColor(C.SIDEBAR_MUTED))
        p.drawText(QRectF(14, 7, r.width() - 40, 14), Qt.AlignLeft | Qt.AlignVCenter, "VIEW")
        p.setFont(self._value_font)
        p.setPen(QColor(C.SIDEBAR_TEXT_HI))
        p.drawText(QRectF(14, 21, r.width() - 40, 18), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        # chevron pointing down
        pen = QPen(QColor(C.SIDEBAR_TEXT), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = r.right() - 18, r.center().y()
        path = QPainterPath(QPointF(cx - 4, cy - 2))
        path.lineTo(cx, cy + 2)
        path.lineTo(cx + 4, cy - 2)
        p.drawPath(path)


class CombinedWindow(QMainWindow):
    def __init__(self, view: str = "Manager"):
        super().__init__()
        self.setWindowTitle("Navigation prototype 4 - Tab island + hover flyout   (⌘D: safe triangle)")
        self.resize(1320, 820)
        self.view = view
        self.categories = VIEWS[view]
        self.current_cat = -1
        self.last_tab: dict = {}
        self.flyout_target = None
        self.nav_items: list = []

        self.root = Root()
        self.setCentralWidget(self.root)
        layout = QHBoxLayout(self.root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.switcher = ViewSwitcher()
        self.switcher.clicked.connect(self._open_view_menu)
        self.sidebar.set_header_widget(self.switcher)

        # content: top bar with the tab island, then pages
        content = styled(QWidget(), "content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.topbar = TopBar()
        self.topbar.setFixedHeight(76)
        self.topbar.search.setFixedWidth(200)
        self.island = TabIsland()
        self.island.currentChanged.connect(self._on_tab_changed)
        self.topbar.set_center(self.island)
        col.addWidget(self.topbar)
        self.pages = PageStack()
        col.addWidget(self.pages, 1)

        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)

        # floating layers (created last so they sit on top)
        self.flyout = Flyout(self.root)
        self.flyout.subClicked.connect(self._on_flyout_clicked)
        self.flyout_anim = QPropertyAnimation(self.flyout, b"pos", self)
        self.flyout_anim.setDuration(170)
        self.flyout_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.overlay = TriangleOverlay(self.root)
        self.overlay.enabled = False  # ⌘D to show
        self.root.overlay = self.overlay

        self.controller = HoverIntentController(self)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.controller.close)
        # "Ctrl" in a QKeySequence means ⌘ on macOS
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self._toggle_overlay)
        self.set_view(view)

    # ---- views --------------------------------------------------------------------
    def set_view(self, view: str) -> None:
        """Rebuild the sidebar for a role and go to its first page."""
        self.controller.reset()
        self.view = view
        self.categories = VIEWS[view]
        self.switcher.setText(view)
        self.sidebar.clear_items()
        self.nav_items = []
        group = None
        for i, cat in enumerate(self.categories):
            if cat.group != group:  # a new "###" section -> divider + label
                self.sidebar.add_section(cat.group)
                group = cat.group
            # Rows with a flyout get their highlight from the controller; single-page
            # rows have no flyout, so they use ordinary mouse hover.
            item = NavItem(cat.name, cat.icon, hover_follows_mouse=not self._has_menu(i))
            item.clicked.connect(lambda _checked=False, i=i: self._on_category_clicked(i))
            self.sidebar.add_widget(item)
            self.nav_items.append(item)
        self.current_cat = -1
        self.last_tab = {}
        self.go_to(0, 0)

    def _open_view_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("islandMenu")  # reuse the tab island's menu style
        menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        for name in VIEWS:
            action = menu.addAction(f"{name} view")
            if name == self.view:
                bold = QFont(menu.font())
                bold.setWeight(QFont.Weight.DemiBold)
                action.setFont(bold)
            action.triggered.connect(lambda _checked=False, name=name: self.set_view(name))
        menu.setMinimumWidth(self.switcher.width())
        menu.exec(self.switcher.mapToGlobal(QPoint(0, self.switcher.height() + 6)))

    def _has_menu(self, index: int) -> bool:
        return len(self.categories[index].subs) > 1

    # ---- queries used by the controller (same contract as prototype 3) --------
    def category_at(self, global_pos: QPointF):
        """Which row with a flyout is under the cursor? Single-page rows don't count."""
        for i, item in enumerate(self.nav_items):
            if self._has_menu(i) and global_rect(item).contains(global_pos):
                return i
        return None

    def flyout_global_rect(self) -> QRectF:
        if self.flyout_target is None:
            return QRectF()
        return QRectF(QPointF(self.root.mapToGlobal(self.flyout_target.topLeft())),
                      QSizeF(self.flyout_target.size()))

    def set_hover_row(self, index) -> None:
        """Light up the row the cursor is resting on while the open-delay counts down."""
        for i, item in enumerate(self.nav_items):
            item.set_highlighted(i == index)

    # ---- flyout show / hide -----------------------------------------------------
    def show_flyout(self, index: int) -> None:
        cat = self.categories[index]
        active_sub = self.last_tab.get(index, 0) if index == self.current_cat else -1
        self.flyout.set_category(cat, active_sub)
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
        self.set_hover_row(index)

    def hide_flyout(self) -> None:
        self.flyout_anim.stop()
        self.flyout.hide()
        self.flyout_target = None
        self.set_hover_row(None)

    # ---- navigation (sidebar, flyout and island all funnel through here) ---------
    def go_to(self, cat_index: int, sub_index: int) -> None:
        if cat_index != self.current_cat:
            self.current_cat = cat_index
            for i, item in enumerate(self.nav_items):
                item.set_active(i == cat_index)
            subs = self.categories[cat_index].subs
            # set_tabs emits currentChanged -> _on_tab_changed shows the page
            self.island.set_tabs([s.name for s in subs], sub_index, [s.tentative for s in subs])
            self.island.setVisible(len(subs) > 1)
        else:
            self.island.set_current(sub_index)  # same category: just slide the pill

    def _on_tab_changed(self, tab: int) -> None:
        self.last_tab[self.current_cat] = tab
        cat = self.categories[self.current_cat]
        sub = cat.subs[tab]
        self.topbar.set_crumb(*crumb_parts(cat, sub))
        self.pages.show_page(cat, sub)

    def _on_category_clicked(self, index: int) -> None:
        self.go_to(index, self.last_tab.get(index, 0))
        self.controller.dismiss_after_click(index)

    def _on_flyout_clicked(self, sub_index: int) -> None:
        if self.controller.active is not None:
            self.go_to(self.controller.active, sub_index)
        self.controller.close()

    def _toggle_overlay(self) -> None:
        self.overlay.enabled = not self.overlay.enabled
        self.overlay.update()


def main():
    app = QApplication(sys.argv)
    apply_theme(app, ISLAND_QSS + FLYOUT_QSS)
    window = CombinedWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
