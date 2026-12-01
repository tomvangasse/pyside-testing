"""
Prototype 4 - Tab island + hover flyout, combined.

  * Sidebar categories open a flyout of their sub-pages on hover (with the safe
    triangle from prototype 3), and the top bar shows the current category's
    sub-pages as a tab island (from prototype 1). Both stay in sync.
  * HOVER INTENT: the first flyout only appears after you rest on a category for
    OPEN_DELAY_MS. Sweeping the mouse across the sidebar on the way somewhere
    else therefore doesn't flash menus at you.
  * Once a flyout IS open, moving onto another category switches instantly - the
    user has shown they're browsing menus, so making them wait again would feel
    sluggish. (When the flyout closes, the delay applies again.)
  * Press ⌘D to show/hide the safe-triangle debug overlay.

Nothing is copied from the other prototypes - TabIsland, Flyout, the overlay and
the safe-triangle controller are imported and reused. The only new behaviour,
the open delay, is added by subclassing the controller: a small, focused
extension instead of a second copy of the triangle logic.

Run:  .venv/bin/python nav_prototypes/nav4_combined.py
"""
import sys

from PySide6.QtCore import QPoint, QPointF, QPropertyAnimation, QEasingCurve, QRect, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from common import CATEGORIES, NavItem, PageStack, Sidebar, TopBar, apply_theme, styled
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


class CombinedWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Navigation prototype 4 - Tab island + hover flyout   (⌘D: safe triangle)")
        self.resize(1320, 820)
        self.current_cat = -1
        self.last_tab: dict = {}
        self.flyout_target = None

        self.root = Root()
        self.setCentralWidget(self.root)
        layout = QHBoxLayout(self.root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # sidebar: highlight is driven by the controller, not raw mouse hover
        self.sidebar = Sidebar()
        self.nav_items = []
        group = None
        for i, cat in enumerate(CATEGORIES):
            if cat.group != group:
                self.sidebar.add_section(cat.group)
                group = cat.group
            item = NavItem(cat.name, cat.icon, badge=cat.badge, hover_follows_mouse=False)
            item.clicked.connect(lambda _checked=False, i=i: self._on_category_clicked(i))
            self.sidebar.add_widget(item)
            self.nav_items.append(item)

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
        self.pages = PageStack(show_header=True)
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
        self.go_to(0, 0)

    # ---- queries used by the controller (same contract as prototype 3) --------
    def category_at(self, global_pos: QPointF):
        for i, item in enumerate(self.nav_items):
            if global_rect(item).contains(global_pos):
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
        cat = CATEGORIES[index]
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
            # set_tabs emits currentChanged -> _on_tab_changed shows the page
            self.island.set_tabs([s.name for s in CATEGORIES[cat_index].subs], sub_index)
        else:
            self.island.set_current(sub_index)  # same category: just slide the pill

    def _on_tab_changed(self, tab: int) -> None:
        self.last_tab[self.current_cat] = tab
        cat = CATEGORIES[self.current_cat]
        sub = cat.subs[tab]
        self.topbar.set_crumb(cat.name, sub.name)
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
