"""
Bridge to the navigation prototypes in nav_prototypes/.

The app's navigation IS prototype 4 (tab island + hover flyout with hover
intent). Rather than copy ~1,500 lines, we import the finished widgets from the
prototype files, so there is one source of truth: improve a widget there and the
app gets the change.

The prototypes import each other as top-level modules (`from common import C`),
so their folder has to be on sys.path. Doing that HERE, in exactly one place,
keeps the rest of the app importing normally: `from .navkit import TabIsland`.
"""
import sys
from pathlib import Path

_NAV_DIR = Path(__file__).resolve().parents[2] / "nav_prototypes"
if str(_NAV_DIR) not in sys.path:
    sys.path.insert(0, str(_NAV_DIR))

# noqa comments: these imports exist to be re-exported.
from common import (  # noqa: E402,F401
    C, Avatar, BrandMark, Category, NavItem, Sub, TopBar, apply_theme, crumb_parts, fade_in, font,
    paint_icon, proposed_pill, styled,
)
from nav1_tab_island import ISLAND_QSS, TabIsland  # noqa: E402,F401
from nav3_hover_flyout import (  # noqa: E402,F401
    FLYOUT_GAP, FLYOUT_QSS, Flyout, Root, TriangleOverlay, global_rect,
)
from nav4_combined import HoverIntentController  # noqa: E402,F401
