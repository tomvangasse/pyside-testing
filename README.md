# Make-It-All: productivity & knowledge management

A PySide6 desktop app for employees, team leaders and managers: tasks and Kanban
boards, personal to-do lists, a knowledge base, and dashboards that track project
progress, workload, resourcing and training needs.

The navigation is prototype 4 from `nav_prototypes/` (tab island + hover flyout),
imported directly from there. See `makeitall/ui/navkit.py`.

## Running it

Open `run.py` and press your editor's Run button, or from the repository root:

```bash
.venv/bin/python run.py                  # same as: .venv/bin/python -m makeitall
.venv/bin/python -m makeitall            # first run creates data/makeitall.db with demo data
.venv/bin/python -m makeitall --reset    # throw the database away and start fresh
.venv/bin/python -m unittest discover -s tests -t .   # run the tests
```

The sign-in screen lists one-click **demo accounts** (password `Demo-Account-2026!`).
Turn this off with `DEMO_MODE = False` in `makeitall/config.py`.

| Try signing in as | Role | Worth looking at |
|---|---|---|
| Morgan Hale | Manager | Dashboard: Warehouse Sync is under-resourced; Testing is flagged for training |
| Jess Lin | Team leader (Web) | Ryan is overloaded: rebalance him in Task board › Task assignment |
| Dan Fletcher | Team leader (Quality) | Overdue testing tasks on the dashboard |
| Ryan Cole / Chloe Evans | Employee | Drag your own cards on the Kanban board; **Take on** an unassigned task |
| Leo Martins | Employee (Platform) | Can see the restricted "Platform on-call" topic; Ryan can't |

**Keyboard:** ⌘K search the knowledge base · ⌘R refresh the page · ⌘[ / ⌘] (or Alt+←/→, or the
mouse's side buttons) go back / forward through recently visited pages · Esc closes the flyout.
On Windows/Linux use Ctrl instead of ⌘.

## How the code is organised

```
makeitall/
  config.py        every tunable number and design assumption, in one place
  db.py            SQLite schema (constraints enforce the rules too)
  security.py      password hashing (PBKDF2) and validation
  seed.py          demo data, relative to today's date
  services/        ALL reads/writes + permission checks. No Qt in here.
    auth.py  org.py  tasks.py  todos.py  knowledge.py  analytics.py
  ui/
    navkit.py      imports the navigation widgets from nav_prototypes/
    shell.py       main window (sidebar, tab island, page stack)
    nav.py         which pages each role sees, mirroring "UI and system design.md"
    widgets.py     shared building blocks: cards, tiles, bars, tables, forms
    pages/         one module per area
tests/             unit tests for the service layer (in-memory database)
```

The key design decision is the **service layer**. The UI never runs SQL, and every
permission check happens in `services/`, not by hiding buttons. That makes the rules
testable without a GUI, and impossible to bypass from a page that forgot to check.

## Requirements traceability

| # | Requirement | Where |
|---|---|---|
| 1 | Personal to-do list | `services/todos.py`, `ui/pages/todo.py` |
| 2–5 | Tasks for individuals and teams; one assignee; difficulty; my tasks | `services/tasks.py`, `db.py` (single `assignee_id`), `ui/pages/tasks.py` |
| 6–9 | Three roles; multi-team projects; leaders see only their teams; managers see all | `services/org.py` (`insight_teams`, `require_manage_team`) |
| 10 | Dashboards for managers and team leaders | `ui/pages/dashboard.py` |
| 11 | Workload per person, weighted by difficulty | `analytics.team_workload` |
| 12 | How well tasks are allocated | `analytics.allocation_of` |
| 13 | Project progress | `analytics.progress_of`, `schedule_of` |
| 14 | Sufficiently resourced? | `analytics.project_resourcing` |
| 15 | Training needs | `analytics.training_needs` |
| 16–19 | Topics, posts, replies, technical and non-technical | `services/knowledge.py`, `ui/pages/knowledge.py` |
| 20 | Open by default, optionally restricted topics | `knowledge._VISIBLE` (one SQL rule used by every query) |
| 21–25 | Registration, staff email as username, strong passwords, one account each, staff only | `services/auth.py`, `security.py`, `UNIQUE COLLATE NOCASE` in `db.py` |
| 26 | Can't be used to target individuals | see below |

### Data protection (requirement 26)
- Analytics are only available to managers and the team's own leader, checked in the service layer.
- Workload lists are sorted by **name**, never by load: the aim is balancing work, not ranking people.
- Training needs are reported per **skill area**, never per person, and areas with fewer than
  `MIN_GROUP_SIZE` (3) tasks are hidden, because a "group" of one or two tasks identifies someone.
- Sign-in gives the same message (and takes the same time) for unknown emails and wrong passwords,
  so it can't be used to discover who works here.
- To-do lists are private to their owner; restricted topics don't appear in lists or search.

### Design assumptions (the spec left these open)
- **Difficulty** is 1–5 points (1 ≈ an hour or two … 5 ≈ most of a week); one person
  finishes about 8 points a week (`POINTS_PER_PERSON_WEEK`).
- **Statuses**: To do → In progress → In review → Done. Due dates are optional.
- **Managers** create projects and teams and choose leaders. Making someone a team's leader
  promotes them to Team leader; when they lead no team any more they go back to Employee.
- New registrations are Employees.
- Team leaders create tasks for their teams. Employees can pick up unassigned tasks in their
  teams and hand back ones they haven't started (the "Task assignment?" page in the design doc).
