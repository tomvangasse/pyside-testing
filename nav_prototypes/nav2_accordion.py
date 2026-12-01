"""
Prototype 2 - Accordion sidebar.

Click a category to expand its sub-pages underneath it; every category below
slides down by exactly the height of the opened list (and back up on close).

How "everything moves the correct amount" works without any manual maths:
  * Each AccordionSection is [header row] + [body widget holding the sub rows],
    stacked in the sidebar's QVBoxLayout.
  * We never move widgets ourselves. We animate the body's `maximumHeight`
    from 0 -> its natural height (layout().sizeHint().height()).
  * Every animation frame changes a size constraint, which makes the layout
    re-run. The layout then positions every following section, so they glide
    down in perfect sync with the opening list.
  * The sub rows have a fixed height, so while the body is shorter than its
    content they are simply clipped (a "reveal"), not squashed.

Toggle "Single-open" in the top bar to switch between classic accordion
behaviour (opening one closes the others) and independent sections.

Run:  .venv/bin/python nav_prototypes/nav2_accordion.py
"""
import sys

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QMainWindow, QSizePolicy, QVBoxLayout, QWidget,
)

from common import C, CATEGORIES, NavItem, PageStack, Sidebar, TopBar, apply_theme, styled

ANIM_MS = 280


class SubList(QWidget):
    """Holds the sub-page rows and paints the thin vertical guide line beside them."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(QPen(QColor(C.SIDEBAR_GUIDE), 1))
        x = NavItem.GUIDE_X + 0.5
        p.drawLine(QPointF(x, 2), QPointF(x, self.height() - 10))


class AccordionSection(QWidget):
    toggled = Signal(object, bool)  # (section, is_expanded)
    subClicked = Signal(int, int)   # (category index, sub index)

    def __init__(self, index: int, cat, parent=None):
        super().__init__(parent)
        self.index = index
        self.cat = cat
        self.expanded = False

        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        self.header = NavItem(cat.name, cat.icon, has_children=True, badge=cat.badge)
        self.header.clicked.connect(lambda: self.set_expanded(not self.expanded))
        col.addWidget(self.header)

        self.body = SubList()
        rows = QVBoxLayout(self.body)
        rows.setContentsMargins(0, 2, 0, 8)
        rows.setSpacing(1)
        self.sub_items = []
        for j, sub in enumerate(cat.subs):
            item = NavItem(sub.name, level=1)
            item.clicked.connect(lambda _checked=False, j=j: self.subClicked.emit(self.index, j))
            rows.addWidget(item)
            self.sub_items.append(item)
        # Fixed vertical policy: the layout gives the body min(sizeHint, maximumHeight)
        self.body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.body.setMinimumHeight(0)
        self.body.setMaximumHeight(0)  # start collapsed
        col.addWidget(self.body)

        # Two animations run together: the list height and the chevron rotation
        self.height_anim = QPropertyAnimation(self.body, b"maximumHeight", self)
        self.chevron_anim = QPropertyAnimation(self.header, b"chevronAngle", self)
        for anim in (self.height_anim, self.chevron_anim):
            anim.setDuration(ANIM_MS)
            anim.setEasingCurve(QEasingCurve.InOutCubic)

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        if expanded == self.expanded:
            return
        self.expanded = expanded
        full_height = self.body.layout().sizeHint().height()
        end_height = full_height if expanded else 0
        end_angle = 90.0 if expanded else 0.0
        if animate:
            # start from the *current* value so clicking mid-animation reverses smoothly
            for anim, start, end in ((self.height_anim, self.body.maximumHeight(), end_height),
                                     (self.chevron_anim, self.header.chevronAngle, end_angle)):
                anim.stop()
                anim.setStartValue(start)
                anim.setEndValue(end)
                anim.start()
        else:
            self.body.setMaximumHeight(end_height)
            self.header.chevronAngle = end_angle
        self.toggled.emit(self, expanded)


class AccordionWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Navigation prototype 2 - Accordion")
        self.resize(1320, 820)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = Sidebar(scrollable=True)
        self.sections = []
        group = None
        for i, cat in enumerate(CATEGORIES):
            if cat.group != group:
                self.sidebar.add_section(cat.group)
                group = cat.group
            section = AccordionSection(i, cat)
            section.toggled.connect(self._on_section_toggled)
            section.subClicked.connect(self.select_page)
            self.sidebar.add_widget(section)
            self.sections.append(section)

        content = styled(QWidget(), "content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.topbar = TopBar()
        self.single_open = QCheckBox("Single-open")
        self.single_open.setToolTip("When on, opening a category collapses the others")
        self.topbar.add_widget(self.single_open)
        col.addWidget(self.topbar)
        self.pages = PageStack(show_header=True)
        col.addWidget(self.pages, 1)

        layout.addWidget(self.sidebar)
        layout.addWidget(content, 1)

        self.sections[0].set_expanded(True, animate=False)
        self.select_page(0, 0)

    def _on_section_toggled(self, section, expanded: bool) -> None:
        if expanded and self.single_open.isChecked():
            for other in self.sections:
                if other is not section:
                    other.set_expanded(False)

    def select_page(self, cat_index: int, sub_index: int) -> None:
        for i, section in enumerate(self.sections):
            # parent row lights up (accent icon) even while collapsed, so you never lose your place
            section.header.set_child_active(i == cat_index)
            for j, item in enumerate(section.sub_items):
                item.set_active(i == cat_index and j == sub_index)
        cat = CATEGORIES[cat_index]
        sub = cat.subs[sub_index]
        self.topbar.set_crumb(cat.name, sub.name)
        self.pages.show_page(cat, sub)


def main():
    app = QApplication(sys.argv)
    apply_theme(app)
    window = AccordionWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
