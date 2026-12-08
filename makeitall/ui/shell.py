"""
The main window: sidebar + top bar with the tab island + the current page.

This is prototype 4 (nav_prototypes/nav4_combined.py) turned into the real
thing. The differences:
  * the role comes from the signed-in account, so the "view switcher" became a
    read-only role chip - nobody can switch themselves into the Manager view;
  * pages are real (see nav.py) and refresh() every time they're shown;
  * the sidebar footer shows the signed-in user and a Sign out button;
  * the top-bar search box searches the knowledge base.
"""
from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, QSizeF, Qt, Signal,
)
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from ..config import APP_NAME, APP_TAGLINE, ROLES
from .context import AppContext
from .nav import views_for
from .navkit import (
    FLYOUT_GAP, Avatar, BrandMark, Flyout, HoverIntentController, NavItem, Root, TabIsland, TopBar,
    TriangleOverlay, C, crumb_parts, fade_in, font, global_rect, styled,
)

HISTORY_LIMIT = 30  # how many pages back you can go


class NavArrow(QAbstractButton):
    """A small round back / forward button with a painted chevron."""

    def __init__(self, direction: str, parent=None):
        super().__init__(parent)
        self.direction = direction  # "back" | "forward"
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False

    def sizeHint(self) -> QSize:
        return QSize(30, 30)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        enabled = self.isEnabled()
        if enabled and self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#eef0f3"))
            p.drawEllipse(QRectF(1, 1, 28, 28))
        pen = QPen(QColor(C.TEXT_2 if enabled else "#cfd3da"), 1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        d = -1 if self.direction == "back" else 1  # which way the chevron points
        path = QPainterPath(QPointF(15 - 2.5 * d, 10))
        path.lineTo(15 + 2.5 * d, 15)
        path.lineTo(15 - 2.5 * d, 20)
        p.drawPath(path)


class AppTopBar(TopBar):
    """The prototype's top bar plus back / forward buttons on the left.

    TopBar centres the tab island by measuring what's to its left (the
    breadcrumb). The arrows are to the left too, so _place_center is overridden
    to count them - otherwise the island could slide over them.
    """

    def __init__(self, parent=None):
        self.nav = None  # TopBar.__init__ can trigger _place_center before we exist
        super().__init__(parent)
        self.back = NavArrow("back")
        self.forward = NavArrow("forward")
        self.nav = QWidget()
        row = QHBoxLayout(self.nav)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        row.addWidget(self.back)
        row.addWidget(self.forward)
        self.layout().insertWidget(0, self.nav)

    def _place_center(self) -> None:
        w = self._center
        if w is None or self.nav is None:
            return
        m = self.layout().contentsMargins()
        left_need = m.left() + self.nav.sizeHint().width() + self.layout().spacing() + self.crumb.sizeHint().width()
        right_need = m.right() + self._right.sizeHint().width()
        side = max(left_need, right_need) + self.CENTER_GAP
        width = max(0, min(w.sizeHint().width(), self.width() - 2 * side))
        if hasattr(w, "width_for"):
            width = min(width, w.width_for(width))
        height = w.sizeHint().height()
        w.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)


class AppSidebar(QWidget):
    """The prototypes' dark sidebar, with the app's name and the signed-in user."""

    signOut = Signal()

    def __init__(self, user, parent=None):
        super().__init__(parent)
        styled(self, "sidebar")
        self.setFixedWidth(252)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 18, 0, 14)
        outer.setSpacing(0)

        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 18, 0)
        brand.setSpacing(10)
        brand.addWidget(BrandMark())
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setFont(font(15, QFont.Weight.DemiBold))
        tagline = QLabel(APP_TAGLINE)
        tagline.setProperty("muted", True)
        tagline.setFont(font(11))
        names.addWidget(title)
        names.addWidget(tagline)
        brand.addLayout(names)
        brand.addStretch()
        outer.addLayout(brand)
        outer.addSpacing(16)

        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(12, 0, 12, 14)
        chip = QLabel(f"{ROLES[user.role]} view")
        chip.setObjectName("roleChip")
        chip_row.addWidget(chip)
        outer.addLayout(chip_row)

        self.body = styled(QWidget(), "sidebarBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 8)
        self.body_layout.setSpacing(2)
        self.body_layout.addStretch(1)
        outer.addWidget(self.body, 1)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        outer.addWidget(divider)
        outer.addSpacing(12)
        footer = QHBoxLayout()
        footer.setContentsMargins(18, 0, 14, 0)
        footer.setSpacing(10)
        footer.addWidget(Avatar(user.initials))
        who = QVBoxLayout()
        who.setSpacing(0)
        name = QLabel(user.name)
        name.setFont(font(13, QFont.Weight.Medium))
        mail = QLabel(user.email.split("@")[0])
        mail.setToolTip(user.email)
        mail.setProperty("muted", True)
        mail.setFont(font(11))
        who.addWidget(name)
        who.addWidget(mail)
        footer.addLayout(who, 1)
        out = QPushButton("Sign out")
        out.setObjectName("signOut")
        out.setCursor(Qt.PointingHandCursor)
        out.clicked.connect(self.signOut.emit)
        footer.addWidget(out)
        outer.addLayout(footer)

    def add_widget(self, widget: QWidget) -> None:
        self.body_layout.insertWidget(self.body_layout.count() - 1, widget)

    def add_section(self, text: str) -> None:
        first = self.body_layout.count() == 1
        if not first:
            wrap = QWidget()
            row = QHBoxLayout(wrap)
            row.setContentsMargins(20, 12, 20, 0)
            rule = QFrame()
            rule.setObjectName("divider")
            rule.setFixedHeight(1)
            row.addWidget(rule)
            self.add_widget(wrap)
        lbl = QLabel(text.upper())
        lbl.setObjectName("sectionLabel")
        f = font(11, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        lbl.setFont(f)
        lbl.setContentsMargins(20, 4 if first else 12, 0, 6)
        self.add_widget(lbl)


class MainWindow(QMainWindow):
    signedOut = Signal()

    def __init__(self, db, user):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1360, 860)
        self.setMinimumSize(1100, 680)
        self.ctx = AppContext(db, user, navigate=self.navigate)
        self.categories = views_for(user)
        self.current_cat = -1
        self.last_tab: dict = {}
        self.flyout_target = None
        self.nav_items: list = []
        self._pages: dict = {}
        # Navigation history, like a web browser: a list of (category, tab) and
        # where we are in it. Going somewhere new after going back drops the
        # "forward" part, exactly as browsers do.
        self.history: list = []
        self.history_pos = -1
        self._replaying = False

        self.root = Root()
        self.setCentralWidget(self.root)
        layout = QHBoxLayout(self.root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = AppSidebar(user)
        self.sidebar.signOut.connect(self.signedOut.emit)

        content = styled(QWidget(), "content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.topbar = AppTopBar()
        self.topbar.back.clicked.connect(self.go_back)
        self.topbar.forward.clicked.connect(self.go_forward)
        self.topbar.setFixedHeight(76)
        self.topbar.search.setFixedWidth(220)
        self.topbar.search.setPlaceholderText("Search knowledge base…")
        self.topbar.search.returnPressed.connect(self._search)
        self.island = TabIsland()
        self.island.currentChanged.connect(self._on_tab_changed)
        self.topbar.set_center(self.island)
        col.addWidget(self.topbar)
        self.stack = QStackedWidget()
        col.addWidget(self.stack, 1)

        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)

        # floating layers, created last so they sit on top
        self.flyout = Flyout(self.root)
        self.flyout.subClicked.connect(self._on_flyout_clicked)
        self.flyout_anim = QPropertyAnimation(self.flyout, b"pos", self)
        self.flyout_anim.setDuration(170)
        self.flyout_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.overlay = TriangleOverlay(self.root)
        self.overlay.enabled = False
        self.root.overlay = self.overlay

        self.controller = HoverIntentController(self)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.controller.close)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.topbar.search.setFocus)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.refresh_current)
        # Ctrl means ⌘ on macOS: ⌘[ and ⌘] like Safari/Finder, plus Alt+arrows like Chrome
        for keys, slot in (("Ctrl+[", self.go_back), ("Ctrl+]", self.go_forward),
                           ("Alt+Left", self.go_back), ("Alt+Right", self.go_forward)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        QApplication.instance().installEventFilter(self)  # for the mouse's back/forward side buttons

        group = None
        for i, cat in enumerate(self.categories):
            if cat.group != group:
                self.sidebar.add_section(cat.group)
                group = cat.group
            item = NavItem(cat.name, cat.icon, hover_follows_mouse=not self._has_menu(i))
            item.clicked.connect(lambda _checked=False, i=i: self._on_category_clicked(i))
            self.sidebar.add_widget(item)
            self.nav_items.append(item)
        self.go_to(0, 0)

    def closeEvent(self, event):
        # The controller watches every mouse move in the app; stop it when we go.
        self.controller.close()
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.MouseButtonPress and self.isActiveWindow():
            if event.button() == Qt.BackButton:
                self.go_back()
                return True
            if event.button() == Qt.ForwardButton:
                self.go_forward()
                return True
        return False

    # ---- history ------------------------------------------------------------------
    def _record(self, cat_index: int, tab: int) -> None:
        if self._replaying:
            return
        entry = (cat_index, tab)
        if self.history_pos >= 0 and self.history[self.history_pos] == entry:
            return  # same page again (e.g. a refresh): not a new step
        del self.history[self.history_pos + 1:]
        self.history.append(entry)
        del self.history[:-HISTORY_LIMIT]
        self.history_pos = len(self.history) - 1
        self._update_arrows()

    def _replay(self, step: int) -> None:
        target = self.history_pos + step
        if not 0 <= target < len(self.history):
            return
        self.history_pos = target
        self._replaying = True
        try:
            self.go_to(*self.history[target])
        finally:
            self._replaying = False
        self._update_arrows()

    def go_back(self) -> None:
        self._replay(-1)

    def go_forward(self) -> None:
        self._replay(+1)

    def _page_name(self, entry) -> str:
        cat = self.categories[entry[0]]
        return " › ".join(crumb_parts(cat, cat.subs[entry[1]]))

    def _update_arrows(self) -> None:
        back_ok, fwd_ok = self.history_pos > 0, self.history_pos < len(self.history) - 1
        self.topbar.back.setEnabled(back_ok)
        self.topbar.forward.setEnabled(fwd_ok)
        self.topbar.back.setToolTip(f"Back to {self._page_name(self.history[self.history_pos - 1])}  (⌘[)"
                                    if back_ok else "Back")
        self.topbar.forward.setToolTip(f"Forward to {self._page_name(self.history[self.history_pos + 1])}  (⌘])"
                                       if fwd_ok else "Forward")

    # ---- pages ----------------------------------------------------------------
    def _show_page(self, cat, sub):
        """Build a page on first visit (lazily), then refresh it on every visit."""
        key = (cat.name, sub.name)
        if key not in self._pages:
            page = sub.factory(self.ctx)
            self._pages[key] = page
            self.stack.addWidget(page)
        page = self._pages[key]
        page.refresh()
        if self.stack.currentWidget() is not page:
            self.stack.setCurrentWidget(page)
            fade_in(page)
        return page

    def refresh_current(self) -> None:
        page = self.stack.currentWidget()
        if page is not None:
            page.refresh()

    def navigate(self, category: str, page: str | None = None):
        """Jump to a page by name, e.g. navigate("Task board", "Kanban board"). Returns the page."""
        for i, cat in enumerate(self.categories):
            if cat.name == category:
                j = next((k for k, s in enumerate(cat.subs) if s.name == page), 0)
                self.go_to(i, j)
                return self.stack.currentWidget()
        return None

    def _search(self) -> None:
        text = self.topbar.search.text().strip()
        page = self.navigate("Knowledge base")
        if page is not None and hasattr(page, "search"):
            page.search(text)

    # ---- queries used by the hover controller (same contract as prototype 3/4) ----
    def _has_menu(self, index: int) -> bool:
        return len(self.categories[index].subs) > 1

    def category_at(self, global_pos: QPointF):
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
        for i, item in enumerate(self.nav_items):
            item.set_highlighted(i == index)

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

    # ---- navigation: sidebar, flyout and island all funnel through here ----------
    def go_to(self, cat_index: int, sub_index: int) -> None:
        if cat_index != self.current_cat:
            self.current_cat = cat_index
            for i, item in enumerate(self.nav_items):
                item.set_active(i == cat_index)
            subs = self.categories[cat_index].subs
            # set_tabs always emits currentChanged -> _on_tab_changed shows the page
            self.island.set_tabs([s.name for s in subs], sub_index, [s.tentative for s in subs])
            self.island.setVisible(len(subs) > 1)
        elif sub_index != self.last_tab.get(cat_index):
            self.island.set_current(sub_index)  # emits currentChanged
        else:
            self._on_tab_changed(sub_index)  # same page clicked again: just refresh it

    def _on_tab_changed(self, tab: int) -> None:
        self.last_tab[self.current_cat] = tab
        self._record(self.current_cat, tab)
        cat = self.categories[self.current_cat]
        sub = cat.subs[tab]
        self.topbar.set_crumb(*crumb_parts(cat, sub))
        self._show_page(cat, sub)

    def _on_category_clicked(self, index: int) -> None:
        self.go_to(index, self.last_tab.get(index, 0))
        self.controller.dismiss_after_click(index)

    def _on_flyout_clicked(self, sub_index: int) -> None:
        if self.controller.active is not None:
            self.go_to(self.controller.active, sub_index)
        self.controller.close()
