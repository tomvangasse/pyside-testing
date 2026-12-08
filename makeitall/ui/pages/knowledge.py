"""
Knowledge base (requirements 16-20): topics | posts | the open post with its replies.

Three panes in a QSplitter, so users can drag the dividers. Search (from the
top bar) swaps the middle pane to show results from every topic you can see.
"""
from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QScrollArea,
    QSplitter, QTextEdit, QVBoxLayout, QWidget,
)

from ...services import knowledge as kb
from ...services import org
from ..widgets import (
    Card, CheckList, FormDialog, Page, attempt, button, clear_layout, confirm, empty, fmt_date, hline,
    label,
)


class KnowledgePage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Knowledge base",
                         "Shared know-how: technical fixes and everyday how-tos. Anyone can post and reply.",
                         scroll=False)
        self.topic_id = None
        self.post_id = None
        self.query = ""

        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(14)

        # ---- topics -------------------------------------------------------------
        left = Card("Topics", fill=True)
        left.head_actions.addWidget(button("+ New", self._new_topic, "link"))
        self.topics = QListWidget()
        self.topics.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.topics.setTextElideMode(Qt.ElideRight)
        self.topics.currentItemChanged.connect(self._topic_picked)
        left.add(self.topics)
        self.topic_tools = QHBoxLayout()
        self.edit_topic_btn = button("Edit", self._edit_topic)
        self.del_topic_btn = button("Delete", self._delete_topic, "danger")
        self.topic_tools.addWidget(self.edit_topic_btn)
        self.topic_tools.addWidget(self.del_topic_btn)
        self.topic_tools.addStretch(1)
        left.add(self.topic_tools)
        left.setMinimumWidth(220)

        # ---- posts --------------------------------------------------------------
        middle = Card(fill=True)
        head = QHBoxLayout()
        self.posts_title = label("", "cardTitle", plain=True)
        head.addWidget(self.posts_title, 1)
        self.new_post_btn = button("+ New post", self._new_post, "link")
        head.addWidget(self.new_post_btn)
        middle.add(head)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search all topics…")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.returnPressed.connect(lambda: self.search(self.search_box.text()))
        self.search_box.textChanged.connect(lambda t: t or self.search(""))
        middle.add(self.search_box)
        self.posts = QListWidget()
        self.posts.setWordWrap(True)
        self.posts.currentItemChanged.connect(self._post_picked)
        middle.add(self.posts)
        middle.setMinimumWidth(280)

        # ---- post view -----------------------------------------------------------
        right = Card(fill=True)
        self.post_scroll = QScrollArea()
        self.post_scroll.setWidgetResizable(True)
        self.post_scroll.setFrameShape(QScrollArea.NoFrame)
        self.post_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        holder = QWidget()
        self.post_view = QVBoxLayout(holder)
        self.post_view.setContentsMargins(0, 0, 6, 0)
        self.post_view.setSpacing(10)
        self.post_scroll.setWidget(holder)
        right.add(self.post_scroll)
        right.setMinimumWidth(360)

        for w in (left, middle, right):
            split.addWidget(w)
        split.setSizes([240, 340, 560])
        split.setStretchFactor(2, 1)
        self.body.addWidget(split, 1)

    # ---- loading --------------------------------------------------------------
    def refresh(self) -> None:
        topics = kb.visible_topics(self.ctx.db, self.ctx.user)
        ids = [t["id"] for t in topics]
        if self.topic_id not in ids:
            self.topic_id = ids[0] if ids else None
        self.topics.blockSignals(True)
        self.topics.clear()
        for t in topics:
            text = f"{t['name']}   ({t['post_count']})"
            item = QListWidgetItem(("🔒 " if t["restricted"] else "") + text)
            item.setData(Qt.UserRole, t["id"])
            item.setToolTip(t["description"] + ("\nRestricted to some teams." if t["restricted"] else ""))
            self.topics.addItem(item)
            if t["id"] == self.topic_id and not self.query:
                self.topics.setCurrentItem(item)
        self.topics.blockSignals(False)
        self._load_posts()

    def _load_posts(self) -> None:
        if self.query:
            rows = kb.search_posts(self.ctx.db, self.ctx.user, self.query)
            self.posts_title.setText(f'{len(rows)} result{"s" * (len(rows) != 1)} for "{self.query}"')
        elif self.topic_id is not None:
            topic = kb.get_topic(self.ctx.db, self.ctx.user, self.topic_id)
            rows = kb.topic_posts(self.ctx.db, self.ctx.user, self.topic_id)
            self.posts_title.setText(topic["name"])
        else:
            rows = []
            self.posts_title.setText("No topics yet")
        self._update_topic_tools()
        self.new_post_btn.setVisible(self.topic_id is not None and not self.query)

        self.posts.blockSignals(True)
        self.posts.clear()
        for p in rows:
            meta = f"{p['author_name'] or 'Former employee'} · {fmt_date(p['created_at'])} · {p['reply_count']} replies"
            if self.query:
                meta = f"{p['topic_name']} · " + meta
            item = QListWidgetItem(f"{p['title']}\n{meta}")
            item.setData(Qt.UserRole, p["id"])
            self.posts.addItem(item)
            if p["id"] == self.post_id:
                self.posts.setCurrentItem(item)
        self.posts.blockSignals(False)
        if self.post_id not in [p["id"] for p in rows]:
            self.post_id = rows[0]["id"] if rows else None
            if rows:
                self.posts.setCurrentRow(0)
        self._show_post()

    def _update_topic_tools(self) -> None:
        can = False
        if self.topic_id is not None and not self.query:
            topic = kb.get_topic(self.ctx.db, self.ctx.user, self.topic_id)
            can = self.ctx.user.is_manager or topic["created_by"] == self.ctx.user.id
        self.edit_topic_btn.setVisible(can)
        self.del_topic_btn.setVisible(can)

    def _show_post(self) -> None:
        clear_layout(self.post_view)
        if self.post_id is None:
            self.post_view.addWidget(empty("Pick a post to read it, or start a new one."))
            self.post_view.addStretch(1)
            return
        user, db = self.ctx.user, self.ctx.db
        post = kb.get_post(db, user, self.post_id)
        self.post_view.addWidget(label(post["topic_name"].upper(), "pageSection"))
        self.post_view.addWidget(label(post["title"], "h2", wrap=True, plain=True))
        self.post_view.addWidget(label(f"{post['author_name'] or 'Former employee'} · {fmt_date(post['created_at'])}", "small", plain=True))
        body = label(post["body"], wrap=True, plain=True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.post_view.addWidget(body)
        tools = QHBoxLayout()
        if post["author_id"] == user.id:
            tools.addWidget(button("Edit", lambda: self._edit_post(post)))
        if post["author_id"] == user.id or user.is_manager:
            tools.addWidget(button("Delete post", self._delete_post, "danger"))
        tools.addStretch(1)
        self.post_view.addLayout(tools)
        self.post_view.addWidget(hline())

        replies = kb.post_replies(db, user, self.post_id)
        self.post_view.addWidget(label(f"{len(replies)} repl{'y' if len(replies) == 1 else 'ies'}", "cardTitle"))
        for r in replies:
            box = QVBoxLayout()
            box.setSpacing(2)
            meta = QHBoxLayout()
            meta.addWidget(label(f"<b>{escape(r['author_name'] or 'Former employee')}</b> "
                                 f"<span style='color:#9ca3af'>· {fmt_date(r['created_at'])}</span>"))
            meta.addStretch(1)
            if r["author_id"] == user.id or user.is_manager:
                meta.addWidget(button("Delete", lambda rid=r["id"]: self._delete_reply(rid), "link"))
            box.addLayout(meta)
            text = label(r["body"], wrap=True, plain=True)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            box.addWidget(text)
            self.post_view.addLayout(box)

        self.reply_box = QPlainTextEdit()
        self.reply_box.setPlaceholderText("Write a reply…")
        self.reply_box.setFixedHeight(80)
        self.post_view.addWidget(self.reply_box)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Reply", self._reply, "primary"))
        self.post_view.addLayout(row)
        self.post_view.addStretch(1)

    # ---- selection --------------------------------------------------------------
    def _topic_picked(self, item, _prev) -> None:
        if item is None:
            return
        self.query = ""
        self.search_box.blockSignals(True)
        self.search_box.clear()
        self.search_box.blockSignals(False)
        self.topic_id = item.data(Qt.UserRole)
        self.post_id = None
        self._load_posts()

    def _post_picked(self, item, _prev) -> None:
        if item is not None:
            self.post_id = item.data(Qt.UserRole)
            self._show_post()

    def search(self, text: str) -> None:
        """Called by this page's search box and by the top bar's search box."""
        self.query = text.strip()
        if self.search_box.text() != text:
            self.search_box.blockSignals(True)
            self.search_box.setText(text)
            self.search_box.blockSignals(False)
        if self.query:
            self.topics.clearSelection()
        self.post_id = None
        self.refresh()

    # ---- actions ------------------------------------------------------------------
    def _topic_dialog(self, topic=None) -> None:
        db, user = self.ctx.db, self.ctx.user
        name = QLineEdit(topic["name"] if topic else "")
        desc = QLineEdit(topic["description"] if topic else "")
        restricted = QCheckBox("Only some teams can see this topic")
        teams_list = CheckList([(t["name"], t["id"]) for t in org.all_teams(db)],
                               kb.topic_team_ids(db, topic["id"]) if topic else ())
        restricted.setChecked(bool(topic and topic["restricted"]))
        teams_list.setEnabled(restricted.isChecked())
        restricted.toggled.connect(teams_list.setEnabled)

        def save():
            self.topic_id = kb.save_topic(db, user, topic["id"] if topic else None, name.text(), desc.text(),
                                          restricted.isChecked(), teams_list.values())

        dlg = FormDialog(self, "Edit topic" if topic else "New topic", save)
        dlg.add("Name", name)
        dlg.add("Description", desc)
        dlg.add("Access", restricted)
        dlg.add("Teams", teams_list)
        if dlg.exec():
            self.query = ""
            self.refresh()

    def _new_topic(self) -> None:
        self._topic_dialog()

    def _edit_topic(self) -> None:
        self._topic_dialog(kb.get_topic(self.ctx.db, self.ctx.user, self.topic_id))

    def _delete_topic(self) -> None:
        if confirm(self, "Delete this topic and every post in it? This can't be undone."):
            if attempt(self, kb.delete_topic, self.ctx.db, self.ctx.user, self.topic_id):
                self.topic_id = None
                self.refresh()

    def _post_dialog(self, post=None) -> None:
        title = QLineEdit(post["title"] if post else "")
        body = QTextEdit()
        body.setAcceptRichText(False)
        body.setPlainText(post["body"] if post else "")
        body.setMinimumHeight(220)

        def save():
            if post:
                kb.update_post(self.ctx.db, self.ctx.user, post["id"], title.text(), body.toPlainText())
            else:
                self.post_id = kb.create_post(self.ctx.db, self.ctx.user, self.topic_id, title.text(),
                                              body.toPlainText())

        dlg = FormDialog(self, "Edit post" if post else "New post", save, "Publish" if not post else "Save")
        dlg.setMinimumWidth(620)
        dlg.add("Title", title)
        dlg.add("Post", body)
        if dlg.exec():
            self.refresh()

    def _new_post(self) -> None:
        self._post_dialog()

    def _edit_post(self, post) -> None:
        self._post_dialog(post)

    def _delete_post(self) -> None:
        if confirm(self, "Delete this post and its replies? This can't be undone."):
            if attempt(self, kb.delete_post, self.ctx.db, self.ctx.user, self.post_id):
                self.post_id = None
                self.refresh()

    def _reply(self) -> None:
        if attempt(self, kb.add_reply, self.ctx.db, self.ctx.user, self.post_id, self.reply_box.toPlainText()):
            self.refresh()

    def _delete_reply(self, reply_id: int) -> None:
        if confirm(self, "Delete this reply?"):
            if attempt(self, kb.delete_reply, self.ctx.db, self.ctx.user, reply_id):
                self.refresh()
