"""
Prototype 1 - Sidebar categories + a floating "tab island".

Click a category in the sidebar; its sub-pages appear as tabs in a pill-shaped
"island" centred in the top bar. The dark highlight slides between tabs.

How the sliding highlight works (the interesting bit):
  1. TabIsland paints its own background and the highlight in paintEvent().
     The tab buttons are transparent children drawn ON TOP of that.
  2. The highlight's geometry is stored in `indicatorRect`, declared as a Qt
     Property. That makes it visible to Qt's meta-object system...
  3. ...so QPropertyAnimation can interpolate it from the old tab's rectangle
     to the new tab's rectangle, calling the setter (-> update() -> repaint)
     every frame. QRectF interpolation is built into Qt.

Too many tabs to fit? (try "Projects", which has 9)
  * The island positions its buttons itself in _relayout() instead of using a
    QHBoxLayout - it needs to know exactly which tabs fit, and hide the rest.
  * Tabs that don't fit fold into a "More ▾" button that opens a menu. If the
    selected tab is one of the folded ones, the button shows its name and the
    highlight sits on it, so you never lose track of where you are.
  * The top bar gives the island only the space between the breadcrumb and the
    search box, so a long tab list can no longer force the window wider.

Run:  .venv/bin/python nav_prototypes/nav1_tab_island.py
"""
import sys

from PySide6.QtCore import (
    Property, QAbstractAnimation, QEasingCurve, QPoint, QPropertyAnimation, QRectF, QSize,
    Qt, Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QGraphicsDropShadowEffect, QHBoxLayout, QMainWindow, QMenu, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from common import C, CATEGORIES, NavItem, PageStack, PROPOSED_TIP, Sidebar, TopBar, apply_theme, crumb_parts, styled

ISLAND_QSS = """
QPushButton#islandTab {
    background: transparent; border: none; color: @MUTED;
    padding: 10px 22px; font-size: 14px; font-weight: 500;
}
QPushButton#islandTab:hover:!checked { color: @TEXT; }
QPushButton#islandTab:checked { color: white; }
QPushButton#islandTab[tentative="true"] { font-style: italic; }

QMenu#islandMenu {
    background: @CARD; border: 1px solid @BORDER; border-radius: 10px; padding: 6px;
}
QMenu#islandMenu::item {
    color: @TEXT_2; padding: 8px 28px 8px 14px; border-radius: 6px; font-size: 14px;
}
QMenu#islandMenu::item:selected { background: #f3f4f6; color: @TEXT; }
"""

MORE_ARROW = "  ▾"


class TabIsland(QWidget):
    """A segmented control with an animated highlight pill and a "More" overflow menu."""

    currentChanged = Signal(int)
    # Emitted when the width we'd like changes (new tabs, or the More label changed).
    # The top bar reacts *synchronously*, so our final size is known before we animate.
    preferredWidthChanged = Signal()
    MARGIN = 5
    SPACING = 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: list = []
        self._current = -1
        self._indicator = QRectF()
        self._hidden: list = []  # indices of tabs currently folded into the More menu

        self._more = self._make_button("More")
        self._more.clicked.connect(self._open_more_menu)
        self._more.hide()
        # Preferred = "I'd like my sizeHint, but can live with less"
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self._anim = QPropertyAnimation(self, b"indicatorRect", self)
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)  # fast start, gentle landing

        # a soft lift; kept small so it isn't clipped by the top bar's edges
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(14)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(17, 24, 39, 22))
        self.setGraphicsEffect(shadow)

    # ---- Qt property used by the animation ----------------------------------
    def _get_indicator(self) -> QRectF:
        return self._indicator

    def _set_indicator(self, rect: QRectF) -> None:
        self._indicator = QRectF(rect)
        self.update()

    indicatorRect = Property(QRectF, _get_indicator, _set_indicator)

    # ---- public API -----------------------------------------------------------
    def set_tabs(self, names: list, current: int = 0, tentative: list = None) -> None:
        """`tentative[i]` True = a "?" page from the design doc: drawn in italics."""
        self._current = -1  # reset first: resizeEvent may fire while we rebuild
        self._anim.stop()
        for b in self._buttons:
            b.hide()
            b.deleteLater()  # freed once control returns to the event loop
        self._buttons = [self._make_button(name) for name in names]
        for i, b in enumerate(self._buttons):
            # `i=i` freezes the loop variable; without it every lambda would see the last i
            b.clicked.connect(lambda _checked=False, i=i: self.set_current(i))
            if tentative and tentative[i]:
                b.setProperty("tentative", True)  # matched by the [tentative="true"] QSS rule
                b.setToolTip(PROPOSED_TIP)
        self.set_current(current, animate=False)

    def set_current(self, index: int, animate: bool = True) -> None:
        if not 0 <= index < len(self._buttons):
            return
        changed = index != self._current
        start = QRectF(self._indicator)  # capture BEFORE anything below snaps it
        self._current = index
        self._relayout()
        # The More label (and so our ideal width) can depend on the current tab.
        # Get re-placed right now, so the layout is final before we pick a target -
        # otherwise we'd animate towards where the button was *before* the resize.
        self.preferredWidthChanged.emit()
        target = self._anchor_rect()
        self._anim.stop()
        if animate and not start.isNull():
            self._anim.setStartValue(start)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_indicator(target)
        if changed:
            self.currentChanged.emit(index)

    # ---- sizing -----------------------------------------------------------------
    def sizeHint(self) -> QSize:
        """The width needed to show EVERY tab. The parent may give us less."""
        widths = [b.sizeHint().width() for b in self._buttons]
        width = 2 * self.MARGIN + sum(widths) + self.SPACING * max(0, len(widths) - 1)
        return QSize(width, 2 * self.MARGIN + self._more.sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(2 * self.MARGIN + self._more_width("More"), self.sizeHint().height())

    # ---- manual layout ------------------------------------------------------------
    def _make_button(self, text: str) -> QPushButton:
        b = QPushButton(text, self)
        b.setObjectName("islandTab")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _more_width(self, label: str) -> int:
        """Measure the More button with a given label (without leaving that label on it)."""
        old = self._more.text()
        self._more.setText(label + MORE_ARROW)
        width = self._more.sizeHint().width()
        self._more.setText(old)
        return width

    def _plan(self, avail: int):
        """Decide how many tabs fit in `avail` px of content width.

        Returns (number of visible tabs, More label or None, content width used).
        """
        n = len(self._buttons)
        widths = [b.sizeHint().width() for b in self._buttons]

        def row_width(k: int) -> int:  # first k tabs, spaced
            return sum(widths[:k]) + self.SPACING * max(0, k - 1)

        if row_width(n) <= avail:
            return n, None, row_width(n)
        # Try showing n-1, n-2, ... tabs + a More button until it fits. The More
        # button's label is the selected tab's name if that tab is folded away,
        # so its width depends on how many tabs are shown.
        for fit in range(n - 1, -1, -1):
            label = self._buttons[self._current].text() if self._current >= fit else "More"
            used = row_width(fit) + (self.SPACING if fit else 0) + self._more_width(label)
            if used <= avail:
                return fit, label, used
        return 0, label, used  # not even More fits; overflow rather than vanish

    def width_for(self, available: int) -> int:
        """Called by the top bar: how wide would I be if given `available` px?

        Lets the island shrink-wrap its visible tabs instead of stretching to fill
        the space (which would leave an empty grey stretch at the end).
        """
        if not self._buttons:
            return 0
        return 2 * self.MARGIN + self._plan(available - 2 * self.MARGIN)[2]

    def _relayout(self) -> None:
        """Show as many tabs as fit; fold the rest into the More button."""
        n = len(self._buttons)
        if n == 0:
            self._more.hide()
            return
        widths = [b.sizeHint().width() for b in self._buttons]
        fit, more_label, _used = self._plan(self.width() - 2 * self.MARGIN)
        self._hidden = list(range(fit, n))

        h = self.height() - 2 * self.MARGIN
        x = self.MARGIN
        for i, b in enumerate(self._buttons):
            if i < fit:
                b.setGeometry(x, self.MARGIN, widths[i], h)
                b.setChecked(i == self._current)
                b.show()
                x += widths[i] + self.SPACING
            else:
                b.hide()
        if more_label is None:
            self._more.hide()
        else:
            self._more.setText(more_label + MORE_ARROW)
            self._more.setGeometry(x, self.MARGIN, self._more.sizeHint().width(), h)
            self._more.setChecked(self._current in self._hidden)
            self._more.show()

    def _anchor_rect(self) -> QRectF:
        """Where the highlight should sit: the current tab, or More if it's folded."""
        if self._current < 0:
            return QRectF()
        owner = self._more if self._current in self._hidden else self._buttons[self._current]
        return QRectF(owner.geometry())

    def _open_more_menu(self) -> None:
        # clicking a checkable button toggles it; put its checked state back
        self._more.setChecked(self._current in self._hidden)
        menu = QMenu(self)
        menu.setObjectName("islandMenu")
        # frameless + translucent lets the stylesheet's rounded corners show on macOS
        menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        for i in self._hidden:
            action = menu.addAction(self._buttons[i].text())
            f = QFont(menu.font())
            if i == self._current:
                f.setWeight(QFont.Weight.DemiBold)
            f.setItalic(bool(self._buttons[i].property("tentative")))
            action.setFont(f)
            action.triggered.connect(lambda _checked=False, i=i: self.set_current(i))
        # open just below the More button, right-aligned with it
        below = self._more.mapToGlobal(QPoint(self._more.width(), self._more.height() + 8))
        menu.exec(below - QPoint(menu.sizeHint().width(), 0))

    # ---- events ---------------------------------------------------------------
    def resizeEvent(self, event):
        # New width -> recompute which tabs fit, then move the highlight with them
        super().resizeEvent(event)
        self._relayout()
        if self._current < 0:
            return
        if self._anim.state() == QAbstractAnimation.Running:
            # Resized mid-slide (e.g. the breadcrumb changed width and the top bar
            # re-placed us): the button may have moved, so retarget the animation.
            self._anim.setEndValue(self._anchor_rect())
        else:
            self._set_indicator(self._anchor_rect())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)  # half-pixel = crisp 1px border
        p.setPen(QPen(QColor(C.BORDER), 1))
        p.setBrush(QColor(C.BG))  # light grey track so it reads as a distinct island on the white bar
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if not self._indicator.isNull():
            ind = self._indicator
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C.TEXT))
            p.drawRoundedRect(ind, ind.height() / 2, ind.height() / 2)
        # the QPushButton children paint after this, on top of the pill


class TabIslandWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Navigation prototype 1 - Tab island")
        self.resize(1320, 820)
        self.current_cat = -1
        self.last_tab: dict = {}  # remember which tab you were on in each category

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # sidebar
        self.sidebar = Sidebar()
        self.items = []
        group = None
        for i, cat in enumerate(CATEGORIES):
            if cat.group != group:
                self.sidebar.add_section(cat.group)
                group = cat.group
            item = NavItem(cat.name, cat.icon)
            item.clicked.connect(lambda _checked=False, i=i: self.select_category(i))
            self.sidebar.add_widget(item)
            self.items.append(item)

        # content: top bar, island, pages
        content = styled(QWidget(), "content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        # the island is centred in a taller top bar, in whatever room is left over
        self.topbar = TopBar()
        self.topbar.setFixedHeight(76)
        self.topbar.search.setFixedWidth(200)  # leave the island room to stay centred
        self.island = TabIsland()
        self.island.currentChanged.connect(self._on_tab_changed)
        self.topbar.set_center(self.island)
        col.addWidget(self.topbar)

        self.pages = PageStack()
        col.addWidget(self.pages, 1)

        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)
        self.select_category(0)

    def select_category(self, index: int) -> None:
        if index == self.current_cat:
            return
        self.current_cat = index
        for i, item in enumerate(self.items):
            item.set_active(i == index)
        cat = CATEGORIES[index]
        # set_tabs() emits currentChanged, which loads the page via _on_tab_changed
        self.island.set_tabs([s.name for s in cat.subs], self.last_tab.get(index, 0),
                             [s.tentative for s in cat.subs])
        self.island.setVisible(len(cat.subs) > 1)  # a single page has nothing to switch between

    def _on_tab_changed(self, tab: int) -> None:
        self.last_tab[self.current_cat] = tab
        cat = CATEGORIES[self.current_cat]
        sub = cat.subs[tab]
        self.topbar.set_crumb(*crumb_parts(cat, sub))
        self.pages.show_page(cat, sub)


def main():
    app = QApplication(sys.argv)
    apply_theme(app, ISLAND_QSS)
    window = TabIslandWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
