"""
Sign-in and registration (requirements 21-25).

The password rules are shown as a live checklist while you type, using the SAME
function the service layer enforces (security.password_problems), so the hints
and the real rule can never disagree.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import security
from ..config import APP_NAME, COMPANY_DOMAIN, DEMO_MODE, ROLES
from ..services import ServiceError, User, auth
from .navkit import BrandMark
from .theme import ASSETS
from .widgets import button, label


def add_reveal_button(field: QLineEdit) -> None:
    """Put an eye icon inside a password field that toggles showing the text.

    QLineEdit.addAction draws a clickable icon *inside* the box (like the clear
    button in a search field), so no extra layout is needed. The toggle is a
    checkable QAction: checked = visible.
    """
    eye, eye_off = QIcon(str(ASSETS / "eye.svg")), QIcon(str(ASSETS / "eye-off.svg"))
    action = field.addAction(eye, QLineEdit.TrailingPosition)
    action.setCheckable(True)
    action.setToolTip("Show password")

    def toggle(shown: bool) -> None:
        field.setEchoMode(QLineEdit.Normal if shown else QLineEdit.Password)
        action.setIcon(eye_off if shown else eye)
        action.setToolTip("Hide password" if shown else "Show password")

    action.toggled.connect(toggle)
    field.reveal_action = action  # so the window can hide it again after sign-in

RULES = [
    ("at least 10 characters", "10 or more characters"),
    ("a lowercase letter", "a lowercase letter"),
    ("an uppercase letter", "an uppercase letter"),
    ("a number", "a number"),
    ("a symbol", "a symbol, e.g. ! ? # -"),
    ("nothing from your name or email", "not your name or email"),
]


class LoginWindow(QWidget):
    signedIn = Signal(object)  # the User

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle(f"{APP_NAME} — Sign in")
        self.setObjectName("loginBg")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.resize(1000, 700)

        outer = QHBoxLayout(self)
        outer.addStretch(1)
        col = QVBoxLayout()
        col.addStretch(1)
        brand = QHBoxLayout()
        brand.addStretch(1)
        brand.addWidget(BrandMark())
        name = label(APP_NAME)
        name.setStyleSheet("color: white; font-size: 18px; font-weight: 600;")
        brand.addWidget(name)
        brand.addStretch(1)
        col.addLayout(brand)
        col.addSpacing(18)

        row = QHBoxLayout()
        row.setSpacing(18)
        card = QFrame()
        card.setObjectName("loginCard")
        card.setFixedWidth(400)
        card_col = QVBoxLayout(card)
        card_col.setContentsMargins(30, 28, 30, 26)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._sign_in_form())
        self.pages.addWidget(self._register_form())
        card_col.addWidget(self.pages)
        row.addWidget(card, 0, Qt.AlignTop)
        if DEMO_MODE:
            row.addWidget(self._demo_panel(), 0, Qt.AlignTop)
        col.addLayout(row)
        col.addStretch(2)
        outer.addLayout(col)
        outer.addStretch(1)

    # ---- sign in ----------------------------------------------------------------
    def _sign_in_form(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(label("Sign in", "loginTitle"))
        col.addWidget(label("Use your staff email address.", "small"))
        col.addSpacing(6)
        self.email = QLineEdit()
        self.email.setPlaceholderText(f"name@{COMPANY_DOMAIN}")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Password")
        self.password.setEchoMode(QLineEdit.Password)
        add_reveal_button(self.password)
        self.password.returnPressed.connect(self._sign_in)
        self.email.returnPressed.connect(self.password.setFocus)
        col.addWidget(self.email)
        col.addWidget(self.password)
        self.sign_in_error = label("", "error", wrap=True)
        self.sign_in_error.hide()
        col.addWidget(self.sign_in_error)
        go = button("Sign in", self._sign_in, "primary")
        go.setMinimumHeight(38)
        col.addWidget(go)
        switch = QHBoxLayout()
        switch.addWidget(label("New here?", "small"))
        switch.addWidget(button("Create an account", lambda: self._show(1), "link"))
        switch.addStretch(1)
        col.addLayout(switch)
        # The stack is as tall as its tallest page (registration); keep this one's
        # fields together at the top instead of spread over that height.
        col.addStretch(1)
        return w

    def _sign_in(self) -> None:
        try:
            user = auth.sign_in(self.db, self.email.text(), self.password.text())
        except ServiceError as exc:
            self.sign_in_error.setText(str(exc))
            self.sign_in_error.show()
            self.password.selectAll()
            self.password.setFocus()
            return
        self._done(user)

    # ---- register ------------------------------------------------------------------
    def _register_form(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(label("Create an account", "loginTitle"))
        col.addWidget(label(f"For Make-It-All staff only: use your @{COMPANY_DOMAIN} email. "
                            "One account per person.", "small", wrap=True))
        col.addSpacing(6)
        self.r_name = QLineEdit()
        self.r_name.setPlaceholderText("Full name")
        self.r_email = QLineEdit()
        self.r_email.setPlaceholderText(f"name@{COMPANY_DOMAIN}")
        self.r_pw = QLineEdit()
        self.r_pw.setPlaceholderText("Password")
        self.r_pw.setEchoMode(QLineEdit.Password)
        self.r_pw2 = QLineEdit()
        self.r_pw2.setPlaceholderText("Confirm password")
        self.r_pw2.setEchoMode(QLineEdit.Password)
        add_reveal_button(self.r_pw)
        add_reveal_button(self.r_pw2)
        self.r_pw2.returnPressed.connect(self._register)
        for f in (self.r_name, self.r_email, self.r_pw, self.r_pw2):
            col.addWidget(f)
            f.textChanged.connect(self._update_rules)
        self.rule_labels = []
        rules = QVBoxLayout()
        rules.setSpacing(2)
        for _key, text in RULES:
            lbl = label("", "small")
            self.rule_labels.append((lbl, text))
            rules.addWidget(lbl)
        col.addLayout(rules)
        self.reg_error = label("", "error", wrap=True)
        self.reg_error.hide()
        col.addWidget(self.reg_error)
        go = button("Create account", self._register, "primary")
        go.setMinimumHeight(38)
        col.addWidget(go)
        switch = QHBoxLayout()
        switch.addWidget(label("Already registered?", "small"))
        switch.addWidget(button("Sign in", lambda: self._show(0), "link"))
        switch.addStretch(1)
        col.addLayout(switch)
        self._update_rules()
        return w

    def _update_rules(self) -> None:
        problems = set(security.password_problems(self.r_pw.text(), self.r_email.text(), self.r_name.text()))
        typed = bool(self.r_pw.text())
        for (key, _), (lbl, text) in zip(RULES, self.rule_labels):
            ok = typed and key not in problems
            colour = "#0a8a1f" if ok else "#9ca3af"
            lbl.setText(f'<span style="color:{colour}">{"✓" if ok else "○"}&nbsp; {text}</span>')

    def _register(self) -> None:
        try:
            user = auth.register(self.db, self.r_email.text(), self.r_name.text(), self.r_pw.text(), self.r_pw2.text())
        except ServiceError as exc:
            self.reg_error.setText(str(exc))
            self.reg_error.show()
            return
        self._done(user)

    # ---- demo accounts ------------------------------------------------------------
    def _demo_panel(self) -> QWidget:
        from ..seed import DEMO_PASSWORD, PEOPLE, email_for
        panel = QFrame()
        panel.setObjectName("loginCard")
        panel.setFixedWidth(300)
        col = QVBoxLayout(panel)
        col.setContentsMargins(22, 22, 22, 22)
        col.setSpacing(8)
        col.addWidget(label("Demo accounts", "h2"))
        col.addWidget(label(f"One click to sign in. Every demo account's password is {DEMO_PASSWORD}  "
                            "(DEMO_MODE in config.py - turn it off for real use).", "small", wrap=True))
        picks = {"manager": ["Morgan Hale"], "team_leader": ["Jess Lin", "Dan Fletcher"],
                 "employee": ["Ryan Cole", "Chloe Evans"]}
        existing = {r["email"] for r in self.db.execute("SELECT email FROM users")}
        for role, names in picks.items():
            col.addWidget(label(ROLES[role].upper(), "pageSection"))
            for name in names:
                if email_for(name) not in existing:
                    continue
                b = button(name, lambda name=name: self._demo(email_for(name), DEMO_PASSWORD))
                b.setObjectName("demoUser")
                col.addWidget(b)
        return panel

    def _demo(self, email: str, password: str) -> None:
        self._show(0)
        self.email.setText(email)
        self.password.setText(password)
        self._sign_in()

    # ---- helpers ------------------------------------------------------------------
    def _show(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.sign_in_error.hide()
        self.reg_error.hide()

    def _done(self, user: User) -> None:
        # Clear AND re-hide: the login window is reused after sign-out, and a
        # password left in "show" mode would be visible to the next person.
        for f in (self.password, self.r_pw, self.r_pw2):
            f.clear()
            f.reveal_action.setChecked(False)
        self.sign_in_error.hide()
        self.signedIn.emit(user)
