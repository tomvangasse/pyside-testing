"""
Styles for the app's pages, layered on top of the prototypes' theme.

Colour roles for charts and badges (from the data-viz guidance):
  * STATUS_RAMP - task statuses are ordered stages (to do -> done), so they use
    ONE hue from light to dark (a sequential ramp), not four unrelated colours.
  * TONE - reserved "health" colours (good / warn / bad). They always appear
    next to a text label (a badge), never on their own, so colour-blind users
    and people printing in greyscale lose nothing.
"""
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate

from .navkit import C, FLYOUT_QSS, ISLAND_QSS, apply_theme as _apply_base

# QSS url() needs a file path with forward slashes, even on Windows.
ASSETS = Path(__file__).parent / "assets"
CHEVRON = (ASSETS / "chevron-down.svg").as_posix()
CHECK = (ASSETS / "check.svg").as_posix()

STATUS_RAMP = {
    "todo": "#9dc8f7",
    "in_progress": "#519ced",
    "review": "#2370cd",
    "done": "#0e3d7e",
}

TONE = {
    "good": "#0aac23",
    "warn": "#fbb315",
    "serious": "#f18a59",
    "bad": "#dc3c3d",
    "neutral": "#9ca3af",
}

TRACK = "#eceef2"  # empty part of a bar

APP_QSS = """
QWidget#page, QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget > QWidget#page { background: @BG; }
QScrollArea#pageScroll { border: none; background: @BG; }
QLabel#pageSubtitle { color: @MUTED; font-size: 13px; }
QLabel#h2 { font-size: 15px; font-weight: 600; color: @TEXT; }
QLabel#cardTitle { font-size: 14px; font-weight: 600; color: @TEXT; }
QLabel#cardSubtitle { color: @MUTED; font-size: 12px; }
QLabel#statValue { font-size: 26px; font-weight: 600; color: @TEXT; }
QLabel#statCaption { color: @MUTED; font-size: 12px; font-weight: 500; }
QLabel#statHint { color: @FAINT; font-size: 12px; }
QLabel#small { color: @MUTED; font-size: 12px; }
QLabel#meterValue { color: @TEXT; font-size: 13px; font-weight: 600; min-width: 36px; }
QLabel#error { color: #b91c1c; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 8px 10px; }
QLabel#notice { color: #166534; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 8px 10px; }
QLabel#badge { background: #f3f4f6; color: @TEXT_2; border-radius: 10px; padding: 2px 9px; font-size: 12px; font-weight: 500; }
QLabel#empty { color: @FAINT; font-size: 13px; padding: 18px; }

QFrame#card { background: @CARD; border: 1px solid @BORDER; border-radius: 12px; }
QFrame#card QLabel { background: transparent; }
QFrame#card[taskLink="true"]:hover { border: 1px solid @ACCENT; }
QLabel#badge[taskLink="true"]:hover { background: @ACCENT_SOFT; }
QFrame#pickedRow { background: #f9fafb; border: 1px solid #eef0f3; border-radius: 8px; }
QFrame#hr { background: @BORDER; border: none; }

/* ---- buttons ---- */
QPushButton {
    background: @CARD; color: @TEXT_2; border: 1px solid @BORDER; border-radius: 8px;
    padding: 7px 14px; font-weight: 500;
}
QPushButton:hover { background: #f9fafb; border-color: #d1d5db; }
QPushButton:pressed { background: #f3f4f6; }
QPushButton:disabled { color: @FAINT; background: #f9fafb; }
QPushButton[kind="primary"] { background: @ACCENT; color: white; border: 1px solid @ACCENT; }
QPushButton[kind="primary"]:hover { background: @ACCENT_HOVER; border-color: @ACCENT_HOVER; }
QPushButton[kind="primary"]:disabled { background: #c7c5fb; border-color: #c7c5fb; }
QPushButton[kind="danger"] { color: #b91c1c; }
QPushButton[kind="danger"]:hover { background: #fef2f2; border-color: #fecaca; }
QPushButton[kind="link"] { background: transparent; border: none; color: @ACCENT; padding: 4px 6px; }
QPushButton[kind="link"]:hover { color: @ACCENT_HOVER; text-decoration: underline; }

/* ---- inputs ---- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QSpinBox {
    background: @CARD; color: @TEXT; border: 1px solid @BORDER; border-radius: 8px;
    padding: 6px 9px; selection-background-color: @ACCENT_SOFT; selection-color: @TEXT;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {
    border: 1px solid @ACCENT;
}
QComboBox, QDateEdit { min-height: 20px; }
QComboBox::drop-down, QDateEdit::drop-down {
    subcontrol-origin: padding; subcontrol-position: center right; width: 24px; border: none;
}
QComboBox::down-arrow, QDateEdit::down-arrow { image: url(@CHEVRON); width: 12px; height: 12px; }
/* Drop-down lists. The ::item rules only apply because ComboPolisher (below)
   gives every combo box a QStyledItemDelegate. */
QComboBox QAbstractItemView {
    background: @CARD; color: @TEXT; border: 1px solid @BORDER; border-radius: 8px;
    padding: 4px; outline: none;
}
QComboBox QAbstractItemView::item { min-height: 30px; padding: 0 10px; border-radius: 6px; color: @TEXT; }
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {
    background: @ACCENT_SOFT; color: @TEXT;
}
QComboBox QFrame { background: @CARD; border: none; }
QListView#completerPopup { background: @CARD; color: @TEXT; border: 1px solid @BORDER; padding: 4px; outline: none; }
QListView#completerPopup::item { min-height: 30px; padding: 0 10px; border-radius: 6px; }
QListView#completerPopup::item:hover, QListView#completerPopup::item:selected { background: @ACCENT_SOFT; color: @TEXT; }  /* the popup's outer container */

/* Checkboxes: drawn entirely by the stylesheet, so they look the same on every OS. */
QCheckBox { color: @TEXT_2; spacing: 8px; }
QCheckBox::indicator, QListWidget::indicator {
    width: 16px; height: 16px; border: 1.5px solid #c4c8d0; border-radius: 5px; background: @CARD;
}
QCheckBox::indicator:hover, QListWidget::indicator:hover { border-color: @ACCENT; }
QCheckBox::indicator:checked, QListWidget::indicator:checked {
    background: @ACCENT; border-color: @ACCENT; image: url(@CHECK);
}
QCheckBox::indicator:disabled { background: #f3f4f6; border-color: @BORDER; }
QCheckBox:disabled { color: @FAINT; }

/* Editing a list item in place (the to-do list): the editor has to fit inside
   the row, so drop the normal input padding. */
QListWidget QLineEdit { padding: 0 6px; border-radius: 5px; border: 1px solid @ACCENT; min-height: 0; }
QFormLayout QLabel { color: @TEXT_2; }

/* ---- tables & lists ---- */
QTableWidget, QListWidget, QTreeWidget {
    background: @CARD; border: 1px solid @BORDER; border-radius: 10px; color: @TEXT;
    gridline-color: transparent; selection-background-color: @ACCENT_SOFT; selection-color: @TEXT;
    outline: none;
}
QTableWidget::item { padding: 6px 8px;  /* = CELL_PAD_Y/X in widgets.py */ border-bottom: 1px solid #f1f2f4; }
QListWidget::item { padding: 8px 10px; border-bottom: 1px solid #f1f2f4; }
QListWidget::item:selected, QTableWidget::item:selected { background: @ACCENT_SOFT; color: @TEXT; }
QHeaderView::section {
    background: #fafafb; color: @MUTED; border: none; border-bottom: 1px solid @BORDER;
    padding: 8px; font-size: 12px; font-weight: 600;
}
QTableCornerButton::section { background: #fafafb; border: none; }

QSplitter::handle { background: transparent; }

/* ---- scrollbars: thin rounded handle, no arrows, no track ---- */
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px 2px 2px 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0 2px 2px 2px; }
QScrollBar::handle:vertical { background: rgba(17, 24, 39, 0.16); border-radius: 4px; min-height: 36px; margin: 0 2px; }
QScrollBar::handle:horizontal { background: rgba(17, 24, 39, 0.16); border-radius: 4px; min-width: 36px; margin: 2px 0; }
QScrollBar::handle:hover { background: rgba(17, 24, 39, 0.32); }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QWidget#sidebar QScrollBar::handle:vertical { background: rgba(255, 255, 255, 0.12); }
QToolTip { background: #111827; color: white; border: none; border-radius: 6px; padding: 6px 8px; }
QDialog { background: @BG; }
QMessageBox { background: @CARD; }

/* ---- kanban ---- */
QFrame#column { background: #eef0f4; border-radius: 12px; }
QFrame#column[dropTarget="true"] { background: @ACCENT_SOFT; border: 1px dashed @ACCENT; }
QLabel#columnTitle { font-weight: 600; color: @TEXT_2; }
QLabel#columnSection { color: @FAINT; font-size: 10px; font-weight: 600; padding: 4px 2px 0 2px; }
QPushButton#takeOn { padding: 3px 10px; font-size: 12px; border-radius: 6px; }
QFrame#taskCard { background: @CARD; border: 1px solid @BORDER; border-radius: 10px; }
QFrame#taskCard:hover { border-color: #c9ccd3; }
QFrame#taskCard[mine="true"] { border-left: 3px solid @ACCENT; }
QLabel#taskTitle { font-weight: 500; color: @TEXT; }

/* ---- sign-in ---- */
QWidget#loginBg { background: @SIDEBAR_BG; }
QFrame#loginCard { background: @CARD; border-radius: 16px; }
QLabel#loginTitle { font-size: 22px; font-weight: 600; color: @TEXT; }
QPushButton#demoUser { text-align: left; padding: 8px 12px; }

/* ---- sidebar extras ---- */
QPushButton#signOut {
    background: transparent; border: 1px solid #262a33; color: @SIDEBAR_TEXT; border-radius: 7px;
    padding: 5px 10px; font-size: 12px;
}
QPushButton#signOut:hover { background: @SIDEBAR_HOVER; color: @SIDEBAR_TEXT_HI; }
QLabel#roleChip {
    background: #1d2029; color: @ACCENT_LIGHT; border: 1px solid #262a33; border-radius: 8px;
    padding: 7px 12px; font-size: 12px; font-weight: 600;
}
"""


def light_palette() -> QPalette:
    """The colours Qt uses for anything the stylesheet doesn't mention.

    Without this, Fusion copies the OPERATING SYSTEM's palette: in macOS dark
    mode that means white text and black checkbox squares inside our light UI.
    The app is designed light-only, so say so explicitly.
    """
    pal = QPalette()
    roles = {
        QPalette.Window: C.BG, QPalette.WindowText: C.TEXT, QPalette.Base: C.CARD,
        QPalette.AlternateBase: "#fafafb", QPalette.Text: C.TEXT, QPalette.Button: C.CARD,
        QPalette.ButtonText: C.TEXT_2, QPalette.Highlight: C.ACCENT_SOFT, QPalette.HighlightedText: C.TEXT,
        QPalette.ToolTipBase: C.TEXT, QPalette.ToolTipText: "#ffffff", QPalette.PlaceholderText: C.FAINT,
        QPalette.Link: C.ACCENT, QPalette.BrightText: "#ffffff",
    }
    for role, colour in roles.items():
        pal.setColor(role, QColor(colour))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(C.FAINT))
    return pal


class ComboPolisher(QObject):
    """Gives every QComboBox in the app a QStyledItemDelegate as it's created.

    Gotcha: a combo box's default delegate draws its list items itself and
    ignores `QComboBox QAbstractItemView::item` stylesheet rules. A
    QStyledItemDelegate respects them. Rather than remembering to fix every
    combo box by hand, an application-wide event filter catches each one the
    first time it's styled ("polished").
    """

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Polish and isinstance(obj, QComboBox) and not obj.property("_polished"):
            obj.setProperty("_polished", True)
            obj.setItemDelegate(QStyledItemDelegate(obj))
            # The popup is a separate window: without this its corners show the
            # window colour behind the rounded list.
            obj.view().window().setAttribute(Qt.WA_TranslucentBackground)
        return False


def apply_theme(app) -> None:
    # Fusion is Qt's own cross-platform style. Stylesheets behave the same on it
    # everywhere, whereas the native macOS style ignores parts of them.
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(light_palette())
    app._combo_polisher = ComboPolisher(app)  # keep a reference, or Python garbage-collects it
    app.installEventFilter(app._combo_polisher)
    qss = APP_QSS.replace("@CHEVRON", CHEVRON).replace("@CHECK", CHECK)
    _apply_base(app, ISLAND_QSS + FLYOUT_QSS + qss)


__all__ = ["C", "STATUS_RAMP", "TONE", "TRACK", "apply_theme"]
