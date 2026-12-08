"""
App-wide settings and the design assumptions the spec left open.

The requirements doc lists three things as "unspecified: state as design
assumptions". They are decided here, in one place, so the report can point at
this file and anyone can change them without hunting through the code:

  * Task deadlines and statuses  -> TASK_STATUSES, and every task has an optional due date
  * Who creates projects/teams   -> managers only (enforced in services/org.py)
  * The difficulty scale         -> DIFFICULTY (1-5 "points")
"""
from pathlib import Path

APP_NAME = "Make-It-All"
APP_TAGLINE = "Productivity & knowledge"

# Requirement 25: only staff can register. Registration checks the email domain.
COMPANY_DOMAIN = "make-it-all.co.uk"

# Where the SQLite database lives. One file, created on first run.
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "makeitall.db"

# Shows one-click demo accounts on the sign-in screen. Turn OFF for anything real.
DEMO_MODE = True

ROLES = {
    "employee": "Employee",
    "team_leader": "Team leader",
    "manager": "Manager",
}

# ---- Difficulty (requirement 4) ------------------------------------------------
# A task's difficulty is measured in "points". Rough guide given to users:
DIFFICULTY = {
    1: "Trivial (an hour or two)",
    2: "Easy (about half a day)",
    3: "Medium (about a day)",
    4: "Hard (two to three days)",
    5: "Very hard (most of a week)",
}
DIFFICULTY_SHORT = {1: "Trivial", 2: "Easy", 3: "Medium", 4: "Hard", 5: "Very hard"}

# How many points one person can realistically finish in a working week.
# Used to turn "open points" into "weeks of work" for workload and resourcing.
POINTS_PER_PERSON_WEEK = 8

# ---- Task statuses ---------------------------------------------------------------
# (key stored in the database, label shown in the UI) in board order.
TASK_STATUSES = [
    ("todo", "To do"),
    ("in_progress", "In progress"),
    ("review", "In review"),
    ("done", "Done"),
]
STATUS_LABEL = dict(TASK_STATUSES)
OPEN_STATUSES = ("todo", "in_progress", "review")

# Suggested skill areas for tasks. Training needs are reported per area.
TASK_AREAS = ["Backend", "Frontend", "Testing", "Design", "DevOps", "Documentation", "Data"]

PROJECT_STATUSES = [
    ("planning", "Planning"),
    ("active", "Active"),
    ("on_hold", "On hold"),
    ("completed", "Completed"),
]
PROJECT_STATUS_LABEL = dict(PROJECT_STATUSES)

# ---- Data protection (requirement 26) ----------------------------------------
# Analytics that group tasks (e.g. training needs per skill area) hide any group
# with fewer tasks than this. With only one or two tasks in a group, "this area
# is struggling" would really be "this one person is struggling".
MIN_GROUP_SIZE = 3
