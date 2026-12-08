"""
Start-up: open the database (creating + seeding it on first run), then show the
sign-in window. Signing in opens the main window; signing out closes it and
goes back to sign-in.

Run from the repository root:
    .venv/bin/python -m makeitall            # normal start
    .venv/bin/python -m makeitall --reset    # delete the database and start fresh
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    # Started as a file (e.g. the editor's Run button), so the relative imports
    # below would fail. Hand over to the package's entry point (__main__.py) instead.
    import runpy
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    runpy.run_module("makeitall", run_name="__main__")
    raise SystemExit

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from . import db as database
from .config import APP_NAME, DB_PATH
from .seed import seed
from .ui.login import LoginWindow
from .ui.shell import MainWindow
from .ui.theme import apply_theme


class App:
    """Owns the windows and switches between them."""

    def __init__(self, conn):
        self.db = conn
        self.main = None
        self.login = LoginWindow(conn)
        self.login.signedIn.connect(self.open_main)

    def open_main(self, user) -> None:
        self.main = MainWindow(self.db, user)
        self.main.signedOut.connect(self.sign_out)
        self.main.show()
        self.login.hide()

    def sign_out(self) -> None:
        self.main.close()
        self.main.deleteLater()  # free every page and widget belonging to that user
        self.main = None
        self.login.show()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="makeitall", description=f"{APP_NAME} management system")
    parser.add_argument("--reset", action="store_true", help="delete the database and recreate the demo data")
    parser.add_argument("--db", default=str(DB_PATH), help="database file to use")
    # parse_known_args: Qt has its own command-line options; leave those for QApplication.
    args, qt_args = parser.parse_known_args(argv if argv is not None else sys.argv[1:])

    if args.reset:
        Path(args.db).unlink(missing_ok=True)
    conn = database.connect(args.db)
    if database.is_empty(conn):
        print("First run: creating demo data…")
        seed(conn)

    qt_app = QApplication([sys.argv[0]] + qt_args)
    qt_app.setApplicationName(APP_NAME)
    apply_theme(qt_app)
    app = App(conn)
    app.login.show()
    return qt_app.exec()
