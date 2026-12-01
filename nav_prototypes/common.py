"""
Shared building blocks for the three navigation prototypes.

Everything that is NOT the navigation idea itself lives here, so each nav_*.py
file can focus on one concept:

  * theme colours + the app-wide Qt stylesheet (QSS)
  * demo data (categories, sub-pages, fake table rows / stats)
  * small custom-painted widgets (icons, sidebar rows, sparklines, status pills)
  * build_page(): turns a (category, sub-page) pair into a realistic-looking page

Concepts worth noticing in this file:
  - Custom painting (paintEvent + QPainter) gives you pixel-level control that
    stylesheets can't, e.g. the sidebar rows, icons and sparklines.
  - Qt "properties" (PySide6.QtCore.Property) expose a Python attribute to Qt's
    meta-object system, which is what lets QPropertyAnimation animate it.
  - Pages are built lazily and cached (PageStack) - creating widgets is the
    slow part of most Qt UIs, so only build what the user actually opens.
"""
from __future__ import annotations  # allows `list[Sub]` style hints on Python 3.9

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from PySide6.QtCore import (
    Property, QAbstractAnimation, QEasingCurve, QEvent, QPointF, QPropertyAnimation,
    QRectF, QSize, Qt,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QApplication, QFrame,
    QGraphicsOpacityEffect, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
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
    ROW_LINE = "#f0f1f4"
    TEXT = "#111827"
    TEXT_2 = "#374151"
    MUTED = "#6b7280"
    FAINT = "#9ca3af"
    GREEN = "#16a34a"
    RED = "#dc2626"


COLOR_TOKENS = {k: v for k, v in vars(C).items() if not k.startswith("_")}

# QSS = Qt Style Sheets, a CSS-like language. `@TOKEN` gets replaced by the colour
# above (see apply_theme) so we don't have to fight f-string brace escaping.
BASE_QSS = """
QMainWindow { background: @BG; }
QWidget#content, QWidget#page { background: @BG; }
QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget#qt_scrollarea_viewport { background: @BG; border: none; }

QLabel { color: @TEXT; background: transparent; }
QLabel[muted="true"] { color: @MUTED; }
QLabel#pageTitle { font-size: 22px; font-weight: 600; }
QLabel#cardTitle { font-size: 14px; font-weight: 600; }
QLabel#statLabel { color: @MUTED; font-size: 12px; font-weight: 500; }
QLabel#statValue { font-size: 24px; font-weight: 600; }

QFrame#card { background: @CARD; border: 1px solid @BORDER; border-radius: 12px; }
QFrame#topbar { background: @CARD; border: none; border-bottom: 1px solid @BORDER; }

QLineEdit#search {
    background: @BG; border: 1px solid @BORDER; border-radius: 8px;
    padding: 7px 12px; color: @TEXT;
}
QLineEdit#search:focus { border: 1px solid @ACCENT; background: @CARD; }

QPushButton[kind="primary"] {
    background: @ACCENT; color: white; border: none; border-radius: 8px;
    padding: 8px 14px; font-weight: 600;
}
QPushButton[kind="primary"]:hover { background: @ACCENT_HOVER; }
QPushButton[kind="ghost"] {
    background: @CARD; color: @TEXT_2; border: 1px solid @BORDER; border-radius: 8px;
    padding: 8px 14px; font-weight: 500;
}
QPushButton[kind="ghost"]:hover { background: #f3f4f6; }
QPushButton[kind="link"] { background: transparent; border: none; color: @ACCENT; font-weight: 600; }
QPushButton[kind="link"]:hover { color: @ACCENT_HOVER; }

QTableWidget {
    background: transparent; border: none; color: @TEXT_2; outline: 0;
    selection-background-color: @ACCENT_SOFT; selection-color: @TEXT;
}
QTableWidget::item { border-bottom: 1px solid @ROW_LINE; padding-left: 12px; padding-right: 12px; }
QHeaderView { background: transparent; }
QHeaderView::section {
    background: transparent; color: @FAINT; border: none; border-bottom: 1px solid @BORDER;
    padding-left: 12px; padding-right: 12px; font-size: 11px; font-weight: 600;
}

QCheckBox { color: @TEXT_2; spacing: 8px; }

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
# Demo data
# =============================================================================
@dataclass
class Sub:
    name: str
    desc: str


@dataclass
class Category:
    name: str
    icon: str
    group: str
    subs: list[Sub] = field(default_factory=list)
    badge: str = ""


CATEGORIES: list[Category] = [
    Category("Dashboard", "dashboard", "Workspace", [
        Sub("Overview", "Company-wide KPIs at a glance"),
        Sub("Analytics", "Trends, cohorts and funnels"),
        Sub("Reports", "Scheduled and saved reports"),
    ]),
    Category("Sales", "sales", "Workspace", [
        Sub("Pipeline", "Every open opportunity, by stage"),
        Sub("Deals", "Closed and in-flight deals"),
        Sub("Quotes", "Proposals awaiting a signature"),
        Sub("Forecasts", "Projected revenue by quarter"),
    ], badge="12"),
    Category("Customers", "customers", "Workspace", [
        Sub("Accounts", "Organisations you do business with"),
        Sub("Contacts", "People at your customer accounts"),
        Sub("Segments", "Saved audiences and filters"),
    ]),
    Category("Inventory", "inventory", "Workspace", [
        Sub("Products", "Catalogue, pricing and variants"),
        Sub("Warehouses", "Locations and capacity"),
        Sub("Suppliers", "Vendors and lead times"),
        Sub("Stock movements", "Transfers, receipts and adjustments"),
    ]),
    Category("Finance", "finance", "Workspace", [
        Sub("Invoices", "Billing documents and payment status"),
        Sub("Expenses", "Team spend and receipts"),
        Sub("Payroll", "Monthly payroll runs"),
        Sub("Tax", "VAT returns and filings"),
    ], badge="3"),
    # Worst-case stress test: 9 sub-pages (widest tab island, tallest accordion/flyout)
    Category("Projects", "dashboard", "Workspace", [
        Sub("Overview", "Every project and its health"),
        Sub("Roadmap", "Quarterly plan and themes"),
        Sub("Backlog", "Unscheduled work, ranked"),
        Sub("Sprints", "Current and upcoming iterations"),
        Sub("Milestones", "Key dates and deliverables"),
        Sub("Timesheets", "Hours logged per person"),
        Sub("Budgets", "Spend against plan"),
        Sub("Risks", "Open risks and mitigations"),
        Sub("Documents", "Specs, briefs and sign-offs"),
    ]),
    Category("Team", "team", "Organisation", [
        Sub("Members", "Everyone in your workspace"),
        Sub("Roles & permissions", "Who can see and do what"),
        Sub("Schedules", "Shifts, leave and availability"),
    ]),
    Category("Settings", "settings", "Organisation", [
        Sub("General", "Workspace name, locale and branding"),
        Sub("Billing", "Plan, seats and payment method"),
        Sub("Integrations", "Connected apps and webhooks"),
        Sub("Security", "SSO, 2FA and audit log"),
    ]),
]

# (label, kind) - `kind` picks how a fake value is generated (see _stat_value)
STATS = {
    "Dashboard": [("Revenue", "money"), ("Active users", "int"), ("Conversion", "pct"), ("Avg. session", "dur")],
    "Sales": [("Pipeline value", "money"), ("Open deals", "int"), ("Win rate", "pct"), ("Avg. deal size", "money_s")],
    "Customers": [("Total accounts", "int"), ("New this month", "int_s"), ("Retention", "pct"), ("NPS", "score")],
    "Inventory": [("SKUs tracked", "int"), ("Stock value", "money"), ("Low stock", "int_s"), ("Fill rate", "pct")],
    "Finance": [("Cash on hand", "money"), ("Monthly burn", "money"), ("Gross margin", "pct"), ("Runway", "months")],
    "Projects": [("Active projects", "int_s"), ("On track", "pct"), ("Budget used", "money"), ("Hours logged", "int")],
    "Team": [("Headcount", "int_s"), ("Open roles", "int_s"), ("Utilisation", "pct"), ("Avg. tenure", "years")],
    "Settings": [("Integrations", "int_s"), ("API calls (24h)", "int"), ("Uptime", "uptime"), ("Seats used", "int_s")],
}

# (column header, kind) - "status:A,B,C" columns get coloured pills
TABLES = {
    "Dashboard": [("Report", "report"), ("Owner", "person"), ("Updated", "date"), ("Views", "int"),
                  ("Status", "status:Published,Scheduled,Draft")],
    "Sales": [("Deal", "deal"), ("Account", "company"), ("Owner", "person"), ("Value", "money"),
              ("Close date", "date"), ("Stage", "status:Won,Negotiation,Proposal,Lost")],
    "Customers": [("Account", "company"), ("Contact", "person"), ("Email", "email"), ("Location", "city"),
                  ("MRR", "money_s"), ("Status", "status:Active,Trial,Churned")],
    "Inventory": [("Product", "product"), ("SKU", "sku"), ("Warehouse", "warehouse"), ("On hand", "int"),
                  ("Unit cost", "money_s"), ("Status", "status:In stock,Low stock,Out of stock")],
    "Finance": [("Reference", "ref"), ("Counterparty", "company"), ("Category", "fincat"), ("Date", "date"),
                ("Amount", "money"), ("Status", "status:Paid,Pending,Overdue")],
    "Projects": [("Project", "deal"), ("Client", "company"), ("Lead", "person"), ("Budget", "money"),
                 ("Due", "date"), ("Status", "status:On track,At risk,Blocked")],
    "Team": [("Name", "person"), ("Role", "role"), ("Department", "dept"), ("Location", "city"),
             ("Started", "date"), ("Status", "status:Online,Away,Offline")],
    "Settings": [("Integration", "integration"), ("Scope", "scope"), ("Last sync", "date"), ("Events", "int"),
                 ("Status", "status:Connected,Needs review,Disconnected")],
}

STATUS_TONE = {
    "positive": {"Published", "Won", "Active", "In stock", "Paid", "Online", "Connected", "On track"},
    "warning": {"Scheduled", "Negotiation", "Trial", "Low stock", "Pending", "Away", "Needs review", "At risk"},
    "negative": {"Lost", "Churned", "Out of stock", "Overdue", "Disconnected", "Blocked"},
}
TONE_COLORS = {  # (background, foreground)
    "positive": ("#e8f7ee", "#15803d"),
    "warning": ("#fdf3e1", "#b45309"),
    "negative": ("#fdecec", "#b91c1c"),
    "neutral": ("#eef0f4", "#4b5563"),
}

FIRST = ["Ava", "Liam", "Maya", "Noah", "Zara", "Ethan", "Priya", "Oscar", "Leah", "Kai", "Isla", "Theo", "Nina", "Omar"]
LAST = ["Patel", "Nguyen", "Okafor", "Fischer", "Moreau", "Silva", "Kowalski", "Hughes", "Tanaka", "Reyes", "Bennett"]
COMPANIES = ["Halcyon Labs", "Bluepeak", "Northgate Logistics", "Verdant Foods", "Lumen Health", "Ironbark Ltd",
             "Copperline", "Solstice Media", "Arclight Systems", "Fernhill & Co", "Quayside Retail", "Brightwater"]
PRODUCTS = ["Ergo desk chair", "Standing desk pro", "USB-C dock", "27\" monitor", "ANC headset",
            "Mechanical keyboard", "Laptop sleeve", "HD webcam", "Desk lamp", "Cable kit"]
WAREHOUSES = ["Leicester DC", "Manchester hub", "Bristol north", "Glasgow east", "Rotterdam EU"]
CITIES = ["London", "Manchester", "Berlin", "Amsterdam", "Dublin", "Lisbon", "Toronto", "Austin"]
ROLES = ["Engineer", "Designer", "Product manager", "Account executive", "Data analyst", "Support lead"]
DEPTS = ["Platform", "Growth", "Sales", "Operations", "Finance", "People"]
REPORTS = ["Weekly revenue", "Churn cohort", "Funnel by channel", "Regional sales", "Board pack",
           "Marketing ROI", "Ops scorecard"]
DEALS = ["Annual renewal", "Platform upgrade", "Pilot expansion", "Enterprise licence", "Onboarding package",
         "Multi-year deal"]
FINCAT = ["Software", "Travel", "Payroll", "Hardware", "Marketing", "Office"]
INTEGRATIONS = ["Slack", "Stripe", "HubSpot", "GitHub", "Xero", "Zendesk", "Snowflake", "Google Workspace"]
SCOPES = ["Read only", "Read & write", "Admin", "Webhooks"]
TODAY = date(2026, 12, 1)
RIGHT_ALIGNED = {"money", "money_s", "int"}


def _stat_value(kind: str, rng: random.Random) -> str:
    if kind == "money":
        return f"£{rng.uniform(120, 980):.1f}k"
    if kind == "money_s":
        return f"£{rng.randint(1200, 24000):,}"
    if kind == "int":
        return f"{rng.randint(1200, 48000):,}"
    if kind == "int_s":
        return str(rng.randint(4, 140))
    if kind == "pct":
        return f"{rng.uniform(18, 96):.1f}%"
    if kind == "uptime":
        return f"{rng.uniform(99.5, 99.99):.2f}%"
    if kind == "dur":
        return f"{rng.randint(2, 9)}m {rng.randint(0, 59):02d}s"
    if kind == "score":
        return str(rng.randint(28, 72))
    if kind == "months":
        return f"{rng.randint(9, 30)} mo"
    if kind == "years":
        return f"{rng.uniform(1.2, 4.8):.1f} yrs"
    return "-"


def _cell(kind: str, rng: random.Random) -> str:
    person = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    if kind == "person":
        return person
    if kind == "email":
        first, last = person.lower().split()
        return f"{first}.{last}@{rng.choice(COMPANIES).split()[0].lower()}.com"
    if kind == "company":
        return rng.choice(COMPANIES)
    if kind == "money":
        return f"£{rng.randint(800, 64000):,}"
    if kind == "money_s":
        return f"£{rng.randint(40, 2400):,}"
    if kind == "int":
        return f"{rng.randint(3, 4800):,}"
    if kind == "date":
        return (TODAY - timedelta(days=rng.randint(0, 120))).strftime("%d %b %Y")
    if kind == "sku":
        return f"SKU-{rng.randint(1000, 9999)}"
    if kind == "ref":
        return f"INV-{rng.randint(10000, 99999)}"
    if kind.startswith("status:"):
        options = kind.split(":", 1)[1].split(",")
        weights = [len(options) - i for i in range(len(options))]  # first option most likely
        return rng.choices(options, weights=weights)[0]
    pools = {"product": PRODUCTS, "warehouse": WAREHOUSES, "city": CITIES, "role": ROLES, "dept": DEPTS,
             "report": REPORTS, "deal": DEALS, "fincat": FINCAT, "integration": INTEGRATIONS, "scope": SCOPES}
    return rng.choice(pools.get(kind, ["-"]))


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
    elif name == "sales":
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
        label = QLabel(text.upper())
        label.setObjectName("sectionLabel")
        f = font(11, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)  # QSS has no letter-spacing, so use QFont
        label.setFont(f)
        label.setContentsMargins(20, 14 if self.body_layout.count() > 1 else 4, 0, 6)
        self.add_widget(label)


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
class Sparkline(QWidget):
    def __init__(self, values: list[float], color: str, parent=None):
        super().__init__(parent)
        self.values = values
        self.color = QColor(color)
        self.setFixedSize(84, 30)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lo, hi = min(self.values), max(self.values)
        span = (hi - lo) or 1.0
        w, h, pad = self.width(), self.height(), 3
        pts = [QPointF(pad + i * (w - 2 * pad) / (len(self.values) - 1),
                       h - pad - (v - lo) / span * (h - 2 * pad)) for i, v in enumerate(self.values)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), h)
        area.lineTo(pts[0].x(), h)
        area.closeSubpath()
        grad = QLinearGradient(0, 0, 0, h)
        top = QColor(self.color)
        top.setAlpha(55)
        bottom = QColor(self.color)
        bottom.setAlpha(0)
        grad.setColorAt(0, top)
        grad.setColorAt(1, bottom)
        p.fillPath(area, grad)
        pen = QPen(self.color, 1.8)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPath(line)


class StatCard(QFrame):
    def __init__(self, label: str, kind: str, rng: random.Random, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        delta = rng.uniform(-9, 15)
        up = delta >= 0
        tone = C.GREEN if up else C.RED
        values = [50.0]
        for _ in range(23):  # random walk drifting in the direction of the delta
            values.append(values[-1] + rng.uniform(-5, 5) + delta * 0.6)

        # Layout: [label ....... sparkline]
        #         [big value              ]
        #         [▲ 4.2%  vs last month  ]
        # Stacking vertically keeps each card's minimum width small, so four of them
        # fit side by side even on a ~1000px wide content area.
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 14, 16, 16)
        col.setSpacing(2)
        top = QHBoxLayout()
        lab = QLabel(label)
        lab.setObjectName("statLabel")
        top.addWidget(lab, 0, Qt.AlignTop)
        top.addStretch(1)
        top.addWidget(Sparkline(values, tone))
        col.addLayout(top)
        value = QLabel(_stat_value(kind, rng))
        value.setObjectName("statValue")
        col.addWidget(value)
        trend = QLabel(f'<span style="color:{tone}; font-weight:600">{"▲" if up else "▼"} {abs(delta):.1f}%</span>'
                       f'<span style="color:{C.FAINT}">&nbsp;&nbsp;vs last month</span>')
        trend.setFont(font(12))
        col.addWidget(trend)


class StatusDelegate(QStyledItemDelegate):
    """Draws a table cell as a coloured pill (e.g. a green 'Paid').

    A delegate controls how a model/view cell is painted - the standard way to
    customise individual cells without subclassing the whole table.
    """

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index):
        # 1) let Qt draw the normal cell background (selection, row line) but no text
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, p, opt.widget)

        # 2) draw our pill on top
        tone = next((t for t, names in STATUS_TONE.items() if text in names), "neutral")
        bg, fg = TONE_COLORS[tone]
        f = font(12, QFont.Weight.Medium)
        fm = QFontMetrics(f)
        r = QRectF(option.rect.x() + 12, option.rect.center().y() - 11, fm.horizontalAdvance(text) + 26, 22)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 11, 11)
        p.setBrush(QColor(fg))
        p.drawEllipse(QPointF(r.left() + 10, r.center().y()), 3, 3)
        p.setPen(QColor(fg))
        p.setFont(f)
        p.drawText(r.adjusted(18, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, text)
        p.restore()


def _table_card(cat: Category, sub: Sub, rng: random.Random) -> QFrame:
    columns = TABLES[cat.name]
    rows = 8
    card = QFrame()
    card.setObjectName("card")
    col = QVBoxLayout(card)
    col.setContentsMargins(0, 0, 0, 8)
    col.setSpacing(0)

    head = QHBoxLayout()
    head.setContentsMargins(20, 16, 16, 10)
    title = QLabel(f"Recent {sub.name.lower()}")
    title.setObjectName("cardTitle")
    count = QLabel(f"{rows} of {rng.randint(40, 480)}")
    count.setProperty("muted", True)
    view_all = QPushButton("View all →")
    view_all.setProperty("kind", "link")
    view_all.setCursor(Qt.PointingHandCursor)
    head.addWidget(title)
    head.addSpacing(6)
    head.addWidget(count)
    head.addStretch(1)
    head.addWidget(view_all)
    col.addLayout(head)

    table = QTableWidget(rows, len(columns))
    table.verticalHeader().hide()
    table.setShowGrid(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setFocusPolicy(Qt.NoFocus)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.Stretch)
    header.setFixedHeight(38)
    header.setHighlightSections(False)
    table.verticalHeader().setDefaultSectionSize(46)

    bold = font(13, QFont.Weight.Medium)
    for c, (name, kind) in enumerate(columns):
        h_item = QTableWidgetItem(name.upper())
        align = Qt.AlignRight if kind in RIGHT_ALIGNED else Qt.AlignLeft
        h_item.setTextAlignment(align | Qt.AlignVCenter)
        table.setHorizontalHeaderItem(c, h_item)
        if kind.startswith("status:"):
            table.setItemDelegateForColumn(c, StatusDelegate(table))
        for r in range(rows):
            item = QTableWidgetItem(_cell(kind, rng))
            item.setTextAlignment(align | Qt.AlignVCenter)
            if c == 0:
                item.setFont(bold)
                item.setForeground(QColor(C.TEXT))
            table.setItem(r, c, item)

    # size the table to its rows so the *page* scrolls, not the table
    table.setFixedHeight(header.height() + rows * 46 + 4)
    tbl_wrap = QHBoxLayout()
    tbl_wrap.setContentsMargins(8, 0, 8, 0)
    tbl_wrap.addWidget(table)
    col.addLayout(tbl_wrap)
    return card


def build_page(cat: Category, sub: Sub, show_header: bool = True) -> QWidget:
    """Build a demo page. Seeding the RNG with the page name keeps the data stable between visits."""
    rng = random.Random(f"{cat.name}/{sub.name}")
    scroll = QScrollArea()
    scroll.setObjectName("pageScroll")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # pages reflow to the width instead
    page = styled(QWidget(), "page")
    col = QVBoxLayout(page)
    col.setContentsMargins(32, 24, 32, 32)
    col.setSpacing(20)

    if show_header:
        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(4)
        title = QLabel(sub.name)
        title.setObjectName("pageTitle")
        desc = QLabel(sub.desc)
        desc.setProperty("muted", True)
        titles.addWidget(title)
        titles.addWidget(desc)
        head.addLayout(titles)
        head.addStretch(1)
        for text, kind in (("Export", "ghost"), ("+  Create", "primary")):
            btn = QPushButton(text)
            btn.setProperty("kind", kind)
            btn.setCursor(Qt.PointingHandCursor)
            head.addWidget(btn, 0, Qt.AlignVCenter)
        col.addLayout(head)

    stats = QHBoxLayout()
    stats.setSpacing(16)
    for label, kind in STATS[cat.name]:
        stats.addWidget(StatCard(label, kind, rng))
    col.addLayout(stats)
    col.addWidget(_table_card(cat, sub, rng))
    col.addStretch(1)
    scroll.setWidget(page)
    return scroll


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

    def __init__(self, show_header: bool = True, parent=None):
        super().__init__(parent)
        self.show_header = show_header
        self._pages: dict[tuple[str, str], QWidget] = {}

    def show_page(self, cat: Category, sub: Sub) -> None:
        key = (cat.name, sub.name)
        if key not in self._pages:
            self._pages[key] = build_page(cat, sub, self.show_header)
            self.addWidget(self._pages[key])
        page = self._pages[key]
        if self.currentWidget() is not page:
            self.setCurrentWidget(page)
            fade_in(page)
