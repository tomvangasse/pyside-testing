"""Personal to-do list (requirement 1)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem

from ...services import todos
from ..widgets import Card, Page, attempt, button, label


class TodoPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Todo list", "Private to you - nobody else can see this list.")
        card = Card()
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Add something to do and press Enter…")
        self.entry.returnPressed.connect(self._add)
        row.addWidget(self.entry, 1)
        row.addWidget(button("Add", self._add, "primary"))
        card.add(row)

        self.list = QListWidget()
        self.list.setMinimumHeight(380)
        # itemChanged fires when a checkbox is ticked OR the text is edited in place
        self.list.itemChanged.connect(self._on_item_changed)
        card.add(self.list)

        foot = QHBoxLayout()
        self.count = label("", "small")
        foot.addWidget(self.count)
        foot.addStretch(1)
        foot.addWidget(label("Double-click an item to edit it.", "small"))
        foot.addWidget(button("Delete selected", self._delete, "danger"))
        foot.addWidget(button("Clear completed", self._clear))
        card.add(foot)
        self.body.addWidget(card)

    def refresh(self) -> None:
        # blockSignals: filling the list would otherwise fire itemChanged for every
        # row, and we'd write each one straight back to the database.
        self.list.blockSignals(True)
        self.list.clear()
        rows = todos.list_todos(self.ctx.db, self.ctx.user)
        for row in rows:
            item = QListWidgetItem(row["text"])
            item.setData(Qt.UserRole, row["id"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            item.setCheckState(Qt.Checked if row["done"] else Qt.Unchecked)
            self._style(item)
            self.list.addItem(item)
        self.list.blockSignals(False)
        left = sum(not r["done"] for r in rows)
        self.count.setText(f"{left} to do · {len(rows) - left} done")

    def _style(self, item: QListWidgetItem) -> None:
        f = QFont(item.font())
        f.setStrikeOut(item.checkState() == Qt.Checked)
        item.setFont(f)

    def _add(self) -> None:
        if attempt(self, todos.add_todo, self.ctx.db, self.ctx.user, self.entry.text()):
            self.entry.clear()
            self.refresh()

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        todo_id = item.data(Qt.UserRole)
        attempt(self, todos.set_done, self.ctx.db, self.ctx.user, todo_id, item.checkState() == Qt.Checked)
        attempt(self, todos.rename_todo, self.ctx.db, self.ctx.user, todo_id, item.text())
        # Don't rebuild the list right here: we're inside a signal sent BY one of its
        # items, and refresh() deletes that item. Run it once this signal has finished.
        QTimer.singleShot(0, self.refresh)

    def _delete(self) -> None:
        item = self.list.currentItem()
        if item and attempt(self, todos.delete_todo, self.ctx.db, self.ctx.user, item.data(Qt.UserRole)):
            self.refresh()

    def _clear(self) -> None:
        todos.clear_done(self.ctx.db, self.ctx.user)
        self.refresh()
