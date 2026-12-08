"""
What each role sees in the sidebar - a direct translation of "UI and system design.md".

  ### X section        -> Category.group  (non-clickable divider in the sidebar)
  ##### **Item**       -> Category        (clickable; hover shows its pages)
  bullet points        -> PageSpec        (one tab in the tab island each)
  "?" in the design    -> tentative=True  (shown in italics with a "Proposed" hint)

A PageSpec carries a `factory`: a function that builds the page. Pages are
only built the first time someone opens them (see MainWindow._show_page).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .navkit import Category
from .pages import dashboard, knowledge, projects, tasks, teams, todo


@dataclass
class PageSpec:
    name: str
    desc: str
    factory: Callable  # factory(ctx) -> Page
    tentative: bool = False


def section_of(page_class, section: str) -> Callable:
    """A factory for one section of a multi-tab insights page: section_of(X, "people")(ctx) -> X(ctx, "people")."""
    return lambda ctx: page_class(ctx, section)


def _home(dashboard_page, dash_desc: str) -> list:
    return [
        Category("Dashboard", "dashboard", "Home", [PageSpec("Dashboard", dash_desc, dashboard_page)]),
        Category("Todo list", "todo", "Home", [PageSpec("Todo list", "Your personal to-do list", todo.TodoPage)]),
        Category("Knowledge base", "book", "Home",
                 [PageSpec("Knowledge base", "Topics, how-tos and fixes", knowledge.KnowledgePage)]),
    ]


def _team_insights() -> Category:
    def s(name):
        return section_of(teams.TeamInsightPage, name)
    return Category("Team insights", "team", "Management", [
        PageSpec("Overview", "People, leader, resources, progress, projects, delivery and workload", s("overview")),
        PageSpec("People", "Everyone in this team", s("people")),
        PageSpec("Leader", "Who leads this team", s("leader")),
        PageSpec("Resources", "Capacity compared with the work queued", s("resources")),
        PageSpec("Progress", "Tasks by status, per project", s("progress")),
        PageSpec("Assigned projects", "Projects this team is working on", s("projects")),
        PageSpec("Task delivery", "Tasks delivered on time or late", s("delivery")),
        PageSpec("Workload", "How busy each person is", s("workload")),
    ])


def _my_tasks() -> Category:
    return Category("My tasks", "check", "Tasks", [PageSpec("Assigned tasks", "Tasks assigned to you", tasks.MyTasksPage)])


def _manager() -> list:
    def s(name):
        return section_of(projects.ProjectInsightPage, name)
    return _home(dashboard.ManagerDashboard, "Overview of the company at a glance") + [
        Category("Project insights", "insights", "Management", [
            PageSpec("Overview", "Teams, progress, allocation, resources and training needs", s("overview")),
            PageSpec("Teams", "Teams working on this project", s("teams")),
            PageSpec("Progress", "Completion compared with time used", s("progress")),
            PageSpec("Allocation", "How evenly the work is spread", s("allocation")),
            PageSpec("Resources", "Is there enough capacity to finish on time?", s("resources")),
            PageSpec("Training needs", "Skill areas where work keeps slipping", s("training")),
        ]),
        Category("Project allocation", "folder", "Management", [
            PageSpec("Projects", "Create and modify projects", projects.ProjectsAdminPage),
            PageSpec("Team allocation", "Allocate teams to projects", projects.TeamAllocationPage),
        ]),
        _team_insights(),
        Category("Team management", "settings", "Management", [
            PageSpec("Create teams", "Set up a new team", teams.CreateTeamPage, tentative=True),
            PageSpec("Modify teams", "Change the members and details of a team", teams.ModifyTeamPage, tentative=True),
            PageSpec("Assign leaders", "Choose who leads each team", teams.AssignLeadersPage, tentative=True),
        ]),
    ]


def _team_leader() -> list:
    return _home(dashboard.LeaderDashboard, "Overview of your teams at a glance") + [
        Category("Task board", "kanban", "Tasks", [
            PageSpec("Kanban board", "Your team's tasks by status", tasks.KanbanPage),
            PageSpec("Task creation", "Add new tasks to the board", tasks.TaskCreatePage),
            PageSpec("Task assignment", "Give tasks to team members", tasks.TaskAssignPage),
        ]),
        _my_tasks(),
        _team_insights(),
    ]


def _employee() -> list:
    return _home(dashboard.EmployeeDashboard, "Tasks to do at a glance") + [
        Category("Task board", "kanban", "Tasks", [
            PageSpec("Kanban board", "Your team's tasks by status", tasks.KanbanPage),
            PageSpec("Task assignment", "Pick up or hand back tasks", tasks.PickUpPage, tentative=True),
        ]),
        _my_tasks(),
    ]


def views_for(user) -> list:
    view = {"manager": _manager, "team_leader": _team_leader, "employee": _employee}[user.role]()
    for cat in view:
        cat.view = user.role
    return view
