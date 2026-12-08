"""
Demo data, so the app has something to show the first time it runs.

Every date is relative to *today*, so the dashboards look alive whenever you
run it. A seeded random generator (random.Random(7)) makes the "random" data
the same on every run - handy when you're describing a screenshot in a report.

The data is deliberately imperfect so the analytics have something to find:
  * one person on the Web team is overloaded,
  * the Quality team's "Testing" work is often late (-> training need),
  * "Warehouse Sync" has lots of work left, few people and a close deadline.

Every demo account uses DEMO_PASSWORD (it's printed on the sign-in screen in DEMO_MODE).
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from . import security
from .config import COMPANY_DOMAIN

DEMO_PASSWORD = "Demo-Account-2026!"

PEOPLE = [
    # name, role
    ("Morgan Hale", "manager"),
    ("Priya Nair", "manager"),
    ("Sam Okafor", "team_leader"),
    ("Jess Lin", "team_leader"),
    ("Dan Fletcher", "team_leader"),
    ("Aisha Khan", "team_leader"),
    ("Ryan Cole", "employee"),
    ("Emma Walsh", "employee"),
    ("Leo Martins", "employee"),
    ("Chloe Evans", "employee"),
    ("Omar Haddad", "employee"),
    ("Grace Kim", "employee"),
    ("Noah Price", "employee"),
    ("Mia Turner", "employee"),
    ("Ethan Brooks", "employee"),
    ("Zara Ali", "employee"),
    ("Lucas Grant", "employee"),
    ("Ruby Shaw", "employee"),
]

TEAMS = {
    # name: (leader, members, skill areas, description)
    "Platform": ("Sam Okafor", ["Leo Martins", "Omar Haddad", "Noah Price", "Lucas Grant"],
                 ["Backend", "DevOps"], "APIs, infrastructure and deployment."),
    "Web": ("Jess Lin", ["Ryan Cole", "Emma Walsh", "Grace Kim"],
            ["Frontend", "Design"], "Customer-facing websites and the design system."),
    "Quality": ("Dan Fletcher", ["Chloe Evans", "Mia Turner", "Ruby Shaw"],
                ["Testing", "Documentation"], "Testing, release checks and documentation."),
    "Data & Insights": ("Aisha Khan", ["Ethan Brooks", "Zara Ali"],
                        ["Data", "Backend"], "Reporting, pipelines and data quality."),
}

PROJECTS = [
    # name, description, status, start offset (days from today), length (days), teams
    ("Customer Portal 2.0", "Rebuild of the customer self-service portal.", "active", -70, 120,
     ["Web", "Platform", "Quality"]),
    ("Warehouse Sync", "Real-time stock sync between the warehouse and the web shop.", "active", -50, 55,
     ["Platform", "Data & Insights"]),
    ("Mobile App Refresh", "New look and offline mode for the field-staff app.", "active", -30, 110,
     ["Web", "Quality"]),
    ("Reporting Suite", "Self-service reports for the sales team.", "planning", 10, 90,
     ["Data & Insights"]),
]

TITLES = {
    "Backend": ["Build order history API", "Add pagination to search endpoint", "Migrate auth to OAuth 2",
                "Cache the product catalogue", "Fix race condition in stock updates", "Rate-limit public endpoints",
                "Webhook for order status changes", "Bulk import endpoint", "Audit logging for admin actions",
                "Retry failed payment callbacks"],
    "DevOps": ["Set up staging pipeline", "Containerise the worker service", "Alerting for failed jobs",
               "Rotate TLS certificates", "Nightly database backups", "Blue-green deploys", "Log aggregation"],
    "Frontend": ["Redesign checkout page", "Responsive navigation", "Accessibility fixes from audit",
                 "Form validation messages", "Order tracking page", "Account settings screen",
                 "Offline banner and retry", "Image lazy-loading", "Search filters panel"],
    "Design": ["Wireframes for onboarding", "Icon set refresh", "Usability test sessions",
               "Colour contrast review", "Empty-state illustrations", "Design tokens handover"],
    "Testing": ["Regression tests for payments", "Load test the API gateway", "Automate smoke tests",
                "Cross-browser test pass", "Test plan for offline mode", "Accessibility test pass",
                "Contract tests for stock API", "Release candidate sign-off"],
    "Documentation": ["API reference docs", "Incident response runbook", "User guide for portal",
                      "Release notes template", "Onboarding guide for new staff"],
    "Data": ["Nightly sales ETL", "Stock levels dashboard", "Clean duplicate customer records",
             "Data dictionary", "Forecasting prototype", "Warehouse event stream schema"],
}

TOPICS = [
    # name, description, restricted-to teams (None = everyone), posts [(title, body, [replies])]
    ("Software Development", "Coding standards, tools and good practice.", None, [
        ("How we do code review",
         "Every change needs one approval. Keep pull requests under ~400 lines where you can, "
         "and describe *why* in the description, not just what.",
         ["Can we add a checklist template to the repo?", "Done - see .github/pull_request_template.md"]),
        ("Setting up the dev environment on a new laptop",
         "1. Install Python 3.11 and Git.\n2. Clone the repo.\n3. python -m venv .venv\n"
         "4. .venv/bin/pip install -r requirements.txt\n5. Copy .env.example to .env and ask your lead for keys.",
         ["Step 4 fails on Apple Silicon for me - any ideas?",
          "Install the Xcode command line tools first: xcode-select --install"]),
    ]),
    ("Software Issues", "Known problems and their fixes.", None, [
        ("VPN drops every 30 minutes",
         "Known issue with client 5.2. Upgrade to 5.3 from the Software Centre - it fixes the keep-alive bug.",
         ["Confirmed, 5.3 fixed it for me."]),
        ("Outlook won't open shared calendars",
         "Remove and re-add the calendar: right-click > Remove, then Add calendar > From address book.", []),
    ]),
    ("Printing", "Printers, paper and the print room.", None, [
        ("How to order printing paper",
         "Raise a request in the Facilities portal under Stationery > Paper. Orders placed before 2pm "
         "Tuesday arrive on Thursday. A4 80gsm is the default; ask Facilities for anything else.",
         ["Is there a limit per team?", "Up to 10 reams a month per team without sign-off."]),
        ("Second-floor printer shows 'Tray 2 jam'",
         "Open the right-hand door and pull the green lever down - there's usually a sheet stuck behind it.", []),
    ]),
    ("HR & Admin", "Holidays, expenses and other how-tos.", None, [
        ("Booking annual leave",
         "Book leave in the HR system at least two weeks ahead for anything over three days, "
         "and tell your team leader so they can plan task allocation.", []),
    ]),
    ("Platform on-call", "Runbooks for the Platform on-call rota.", ["Platform"], [
        ("Restarting the worker service",
         "SSH to the bastion, then: sudo systemctl restart worker. Check the queue length drops in Grafana.",
         []),
    ]),
]

TODOS = ["Reply to IT about laptop upgrade", "Book training course", "Update my skills profile",
         "Prepare notes for Monday stand-up", "Read the new security policy", "Submit expenses"]


def email_for(name: str) -> str:
    return name.lower().replace(" ", ".") + "@" + COMPANY_DOMAIN


def seed(db) -> None:
    rng = random.Random(7)
    today = date.today()
    with db:
        ids = {}
        for name, role in PEOPLE:
            cur = db.execute("INSERT INTO users (email, name, role, password_hash) VALUES (?, ?, ?, ?)",
                             (email_for(name), name, role, security.hash_password(DEMO_PASSWORD)))
            ids[name] = cur.lastrowid

        team_ids = {}
        for team, (leader, members, _areas, desc) in TEAMS.items():
            cur = db.execute("INSERT INTO teams (name, description, leader_id) VALUES (?, ?, ?)",
                             (team, desc, ids[leader]))
            team_ids[team] = cur.lastrowid
            for person in [leader] + members:
                db.execute("INSERT INTO team_members VALUES (?, ?)", (cur.lastrowid, ids[person]))

        pools = {area: list(titles) for area, titles in TITLES.items()}
        for name, desc, status, start_off, length, teams in PROJECTS:
            start, due = today + timedelta(days=start_off), today + timedelta(days=start_off + length)
            cur = db.execute("INSERT INTO projects (name, description, status, start_date, due_date) "
                             "VALUES (?, ?, ?, ?, ?)", (name, desc, status, start.isoformat(), due.isoformat()))
            project_id = cur.lastrowid
            for team in teams:
                db.execute("INSERT INTO project_teams VALUES (?, ?)", (project_id, team_ids[team]))
                _seed_tasks(db, rng, today, project_id, name, team, team_ids[team], ids, pools, start, due)

        for name, _role in PEOPLE:
            for text in rng.sample(TODOS, 3):
                db.execute("INSERT INTO todos (user_id, text, done) VALUES (?, ?, ?)",
                           (ids[name], text, int(rng.random() < 0.3)))

        authors = [n for n, _ in PEOPLE]
        for name, desc, restricted, posts in TOPICS:
            cur = db.execute("INSERT INTO topics (name, description, restricted, created_by) VALUES (?, ?, ?, ?)",
                             (name, desc, int(bool(restricted)), ids["Morgan Hale"]))
            topic_id = cur.lastrowid
            for team in restricted or []:
                db.execute("INSERT INTO topic_teams VALUES (?, ?)", (topic_id, team_ids[team]))
            for i, (title, body, replies) in enumerate(posts):
                when = f"{today - timedelta(days=20 - i * 5)} 10:{10 + i:02d}:00"
                author = TEAMS[restricted[0]][0] if restricted else rng.choice(authors)
                post_id = db.execute(
                    "INSERT INTO posts (topic_id, author_id, title, body, created_at) VALUES (?, ?, ?, ?, ?)",
                    (topic_id, ids[author], title, body, when)).lastrowid
                for j, reply in enumerate(replies):
                    db.execute("INSERT INTO replies (post_id, author_id, body, created_at) VALUES (?, ?, ?, ?)",
                               (post_id, ids[rng.choice(authors)], reply, f"{today - timedelta(days=14 - i * 5 - j)} 15:0{j}:00"))


def _seed_tasks(db, rng, today, project_id, project, team, team_id, ids, pools, start, due):
    """Random but plausible filler tasks for one team on one project."""
    leader, members, areas, _ = TEAMS[team]
    people = [ids[m] for m in members]
    count = {"Warehouse Sync": 7, "Reporting Suite": 4}.get(project, 8)
    span = (due - start).days
    for _ in range(count):
        area = rng.choice(areas)
        pool = pools[area]
        title = pool.pop(rng.randrange(len(pool)))
        if not pool:
            pools[area] = list(TITLES[area])  # ran out: allow titles to repeat across projects
        difficulty = rng.choices([1, 2, 3, 4, 5], weights=[2, 4, 5, 3, 1])[0]
        task_due = start + timedelta(days=rng.randint(span // 8, span))
        days_to_due = (task_due - today).days
        testing = area == "Testing"  # the Quality team's testing work tends to slip

        roll = rng.random()
        if project == "Reporting Suite":
            status = "todo"
        elif days_to_due < 0:  # already due: normally finished, testing sometimes isn't
            status = "in_progress" if (testing and roll < 0.4) else "done"
        elif days_to_due < 14:
            status = "review" if roll < 0.3 else ("in_progress" if roll < 0.75 else "done")
        else:
            status = "todo" if roll < 0.7 else "in_progress"

        completed = None
        if status == "done":
            late = rng.random() < (0.6 if testing else 0.05)
            slip = rng.randint(1, 6) if late else rng.randint(-6, 0)
            completed = min(today, task_due + timedelta(days=slip)).isoformat()

        assignee = rng.choice(people)
        if status == "todo" and rng.random() < 0.25:
            assignee = None  # waiting to be allocated
        _insert_task(db, project_id, team_id, title, project, area, difficulty, status, assignee,
                     task_due, ids[leader], completed, start)

    # ---- the storyline (see module docstring) --------------------------------
    soon = lambda days: today + timedelta(days=days)
    if project == "Customer Portal 2.0" and team == "Web":
        # Ryan has been given far too much
        for title, diff, days in [("Rebuild the account dashboard", 5, 6), ("Saved addresses screen", 4, 9),
                                  ("Live chat widget", 4, 12), ("Invoice download page", 3, 15)]:
            _insert_task(db, project_id, team_id, title, project, "Frontend", diff, "in_progress",
                         ids["Ryan Cole"], soon(days), ids[leader], None, start)
        # ...while some work nobody owns yet waits in To do for anyone to take on
        for title, area, diff, days in [("Cookie consent banner", "Frontend", 2, 10),
                                        ("Empty basket illustration", "Design", 1, 14)]:
            _insert_task(db, project_id, team_id, title, project, area, diff, "todo", None, soon(days),
                         ids[leader], None, start)
    if project == "Customer Portal 2.0" and team == "Quality":
        # testing that has slipped past its due date
        for title, who, diff, days in [("Payment edge-case tests", "Chloe Evans", 3, -4),
                                       ("Portal performance test", "Mia Turner", 4, -2)]:
            _insert_task(db, project_id, team_id, title, project, "Testing", diff, "in_progress",
                         ids[who], soon(days), ids[leader], None, start)
    if project == "Warehouse Sync":
        # big chunks of work left with the deadline about a week away
        big = {"Platform": [("Conflict resolution for stock edits", "Backend", 5),
                            ("Message queue between sites", "DevOps", 5),
                            ("Replay missed stock events", "Backend", 4)],
               "Data & Insights": [("Reconcile historical stock", "Data", 5),
                                   ("Stock accuracy report", "Data", 4)]}
        for title, area, diff in big[team]:
            _insert_task(db, project_id, team_id, title, project, area, diff, "todo", None, soon(4),
                         ids[leader], None, start)


def _insert_task(db, project_id, team_id, title, project, area, difficulty, status, assignee,
                 due, created_by, completed, start):
    db.execute(
        """INSERT INTO tasks (project_id, team_id, title, description, area, difficulty, status,
                              assignee_id, due_date, created_by, completed_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (project_id, team_id, title, f"Part of {project}.", area, difficulty, status, assignee,
         due.isoformat(), created_by, completed, f"{start} 09:00:00"))
