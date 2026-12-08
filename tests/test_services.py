"""
Tests for the service layer: accounts, permissions, tasks, knowledge base, analytics.

Run from the repository root:
    .venv/bin/python -m unittest discover -s tests -v

Each test gets a brand-new in-memory database (setUp runs before EVERY test),
so tests can't affect each other and nothing touches the real database file.
"""
import unittest
from datetime import date, timedelta

from makeitall import db as database
from makeitall import security
from makeitall.seed import DEMO_PASSWORD, email_for, seed
from makeitall.services import PermissionDenied, ServiceError, User, analytics, auth, knowledge, org, tasks, todos

# Hashing is deliberately slow; 1,000 rounds keeps the tests quick. Stored
# hashes record their own round count, so verification still works.
security.ITERATIONS = 1_000
GOOD_PASSWORD = "Tr1cky-Horse!"


def make_db():
    conn = database.connect(":memory:")
    seed(conn)
    return conn


def login(conn, name: str) -> User:
    return auth.sign_in(conn, email_for(name), DEMO_PASSWORD)


class SecurityTests(unittest.TestCase):
    def test_hash_round_trip(self):
        stored = security.hash_password("correct horse")
        self.assertTrue(security.verify_password("correct horse", stored))
        self.assertFalse(security.verify_password("wrong horse", stored))

    def test_same_password_gets_different_hashes(self):
        # Different random salts -> different hashes, so equal passwords don't show.
        self.assertNotEqual(security.hash_password("same"), security.hash_password("same"))

    def test_password_rules(self):
        self.assertEqual(security.password_problems(GOOD_PASSWORD), [])
        self.assertIn("a symbol", security.password_problems("Abcdefgh12"))
        self.assertIn("at least 10 characters", security.password_problems("Ab1!"))
        self.assertIn("nothing from your name or email",
                      security.password_problems("Morgan-Rules-1", "morgan.hale@make-it-all.co.uk", "Morgan Hale"))

    def test_only_company_emails(self):
        self.assertIsNone(security.email_problem("a.person@make-it-all.co.uk"))
        self.assertIsNotNone(security.email_problem("a.person@gmail.com"))
        self.assertIsNotNone(security.email_problem("not an email"))


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()

    def test_register_and_sign_in(self):
        user = auth.register(self.db, "New.Person@Make-It-All.co.uk", "New Person", GOOD_PASSWORD, GOOD_PASSWORD)
        self.assertEqual(user.role, "employee")
        self.assertEqual(user.email, "new.person@make-it-all.co.uk")  # stored lower-case
        self.assertEqual(auth.sign_in(self.db, "NEW.PERSON@make-it-all.co.uk", GOOD_PASSWORD).id, user.id)

    def test_one_account_per_email(self):
        auth.register(self.db, "dup@make-it-all.co.uk", "Dup One", GOOD_PASSWORD, GOOD_PASSWORD)
        with self.assertRaisesRegex(ServiceError, "already exists"):
            auth.register(self.db, "DUP@make-it-all.co.uk", "Dup Two", GOOD_PASSWORD, GOOD_PASSWORD)

    def test_external_people_cannot_register(self):
        with self.assertRaises(ServiceError):
            auth.register(self.db, "someone@gmail.com", "Outsider", GOOD_PASSWORD, GOOD_PASSWORD)

    def test_weak_password_rejected(self):
        with self.assertRaisesRegex(ServiceError, "Password needs"):
            auth.register(self.db, "weak@make-it-all.co.uk", "Weak", "password", "password")

    def test_sign_in_failure_does_not_reveal_which_part_was_wrong(self):
        with self.assertRaises(ServiceError) as unknown:
            auth.sign_in(self.db, "nobody@make-it-all.co.uk", "whatever")
        with self.assertRaises(ServiceError) as wrong:
            auth.sign_in(self.db, email_for("Ryan Cole"), "whatever")
        self.assertEqual(str(unknown.exception), str(wrong.exception))


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.manager = login(self.db, "Morgan Hale")
        self.web_lead = login(self.db, "Jess Lin")
        self.employee = login(self.db, "Ryan Cole")  # on the Web team
        self.teams = {t["name"]: t["id"] for t in org.all_teams(self.db)}

    def test_managers_see_every_team_leaders_only_their_own(self):
        self.assertEqual(len(org.insight_teams(self.db, self.manager)), 4)
        self.assertEqual([t["name"] for t in org.insight_teams(self.db, self.web_lead)], ["Web"])
        self.assertEqual(org.insight_teams(self.db, self.employee), [])

    def test_leader_cannot_read_another_teams_analytics(self):
        with self.assertRaises(PermissionDenied):
            analytics.team_workload(self.db, self.web_lead, self.teams["Platform"])

    def test_employee_cannot_read_analytics_even_for_own_team(self):
        with self.assertRaises(PermissionDenied):
            analytics.team_workload(self.db, self.employee, self.teams["Web"])

    def test_employee_cannot_open_other_teams_board(self):
        with self.assertRaises(PermissionDenied):
            tasks.team_tasks(self.db, self.employee, self.teams["Platform"])

    def test_only_managers_manage_projects_and_teams(self):
        with self.assertRaises(PermissionDenied):
            org.save_project(self.db, self.web_lead, None, "Sneaky", "", "active", None, None)
        with self.assertRaises(PermissionDenied):
            org.create_team(self.db, self.employee, "Rebels")


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.lead = login(self.db, "Jess Lin")
        self.ryan = login(self.db, "Ryan Cole")
        self.emma = login(self.db, "Emma Walsh")
        self.web = next(t["id"] for t in org.all_teams(self.db) if t["name"] == "Web")
        self.project = org.team_projects(self.db, self.web)[0]["id"]

    def new_task(self, assignee=None):
        return tasks.create_task(self.db, self.lead, self.web, self.project, "Write tests", "", "Testing", 2,
                                 None, assignee)

    def test_leader_creates_and_assigns(self):
        task_id = self.new_task(self.ryan.id)
        self.assertEqual(tasks.get_task(self.db, task_id)["assignee_name"], "Ryan Cole")

    def test_cannot_assign_outside_the_team(self):
        outsider = login(self.db, "Leo Martins")  # Platform team
        with self.assertRaisesRegex(ServiceError, "members of the task's team"):
            self.new_task(outsider.id)

    def test_difficulty_must_be_on_the_scale(self):
        with self.assertRaises(ServiceError):
            tasks.create_task(self.db, self.lead, self.web, self.project, "Too hard", "", "Testing", 9)

    def test_employee_moves_only_their_own_tasks(self):
        mine = self.new_task(self.ryan.id)
        theirs = self.new_task(self.emma.id)
        tasks.set_status(self.db, self.ryan, mine, "in_progress")
        with self.assertRaises(PermissionDenied):
            tasks.set_status(self.db, self.ryan, theirs, "done")

    def test_employee_can_claim_and_release_but_not_reassign(self):
        free = self.new_task()
        tasks.assign_task(self.db, self.ryan, free, self.ryan.id)     # pick up
        with self.assertRaises(PermissionDenied):
            tasks.assign_task(self.db, self.ryan, free, self.emma.id)  # hand to someone else
        tasks.assign_task(self.db, self.ryan, free, None)              # hand back
        self.assertIsNone(tasks.get_task(self.db, free)["assignee_id"])

    def test_released_task_goes_back_to_todo(self):
        # The board's To do column is where unassigned work is picked up, so a
        # task nobody owns must never be left sitting in "In progress".
        task_id = self.new_task(self.ryan.id)
        tasks.set_status(self.db, self.ryan, task_id, "in_progress")
        tasks.assign_task(self.db, self.ryan, task_id, None)
        self.assertEqual(tasks.get_task(self.db, task_id)["status"], "todo")
        self.assertIn(task_id, [t["id"] for t in tasks.unassigned_tasks_for(self.db, self.emma)])

    def test_done_records_completion_date(self):
        task_id = self.new_task(self.ryan.id)
        tasks.set_status(self.db, self.ryan, task_id, "done", today=date(2026, 12, 1))
        self.assertEqual(tasks.get_task(self.db, task_id)["completed_at"], "2026-12-01")
        tasks.set_status(self.db, self.ryan, task_id, "review")
        self.assertIsNone(tasks.get_task(self.db, task_id)["completed_at"])

    def test_removing_a_member_unassigns_their_open_tasks(self):
        manager = login(self.db, "Morgan Hale")
        task_id = self.new_task(self.ryan.id)
        keep = [u.id for u in org.team_members(self.db, self.web) if u.id != self.ryan.id]
        team = org.get_team(self.db, self.web)
        org.update_team(self.db, manager, self.web, team["name"], team["description"], keep)
        self.assertIsNone(tasks.get_task(self.db, task_id)["assignee_id"])

    def test_emptying_a_team_unassigns_everything(self):
        # Regression test: `x NOT IN ()` must not be written as `NOT IN (NULL)`,
        # which is never true in SQL and silently did nothing.
        manager = login(self.db, "Morgan Hale")
        org.set_team_leader(self.db, manager, self.web, None)
        team = org.get_team(self.db, self.web)
        org.update_team(self.db, manager, self.web, team["name"], "", [])
        still = [t for t in tasks.team_tasks(self.db, manager, self.web)
                 if t["status"] != "done" and t["assignee_id"] is not None]
        self.assertEqual(still, [])


class LeaderRoleTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.manager = login(self.db, "Morgan Hale")

    def test_leading_a_team_makes_you_a_team_leader_and_back(self):
        emma = login(self.db, "Emma Walsh")
        team = org.create_team(self.db, self.manager, "Pilots", leader_id=emma.id)
        self.assertEqual(org.get_user(self.db, emma.id).role, "team_leader")
        org.set_team_leader(self.db, self.manager, team, None)
        self.assertEqual(org.get_user(self.db, emma.id).role, "employee")


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.platform_member = login(self.db, "Leo Martins")
        self.web_member = login(self.db, "Ryan Cole")

    def names(self, user):
        return {t["name"] for t in knowledge.visible_topics(self.db, user)}

    def test_restricted_topic_hidden_from_other_teams(self):
        self.assertIn("Platform on-call", self.names(self.platform_member))
        self.assertNotIn("Platform on-call", self.names(self.web_member))

    def test_restricted_posts_dont_leak_through_search(self):
        self.assertTrue(knowledge.search_posts(self.db, self.platform_member, "worker service"))
        self.assertEqual(knowledge.search_posts(self.db, self.web_member, "worker service"), [])

    def test_search_treats_percent_literally(self):
        self.assertEqual(knowledge.search_posts(self.db, self.web_member, "%"), [])

    def test_anyone_can_post_and_reply(self):
        topic = next(t for t in knowledge.visible_topics(self.db, self.web_member) if t["name"] == "Printing")
        post = knowledge.create_post(self.db, self.web_member, topic["id"], "Toner?", "Where is the toner kept?")
        knowledge.add_reply(self.db, self.platform_member, post, "Cupboard by the lifts.")
        self.assertEqual(len(knowledge.post_replies(self.db, self.web_member, post)), 1)

    def test_only_author_edits_a_post(self):
        topic = knowledge.visible_topics(self.db, self.web_member)[0]
        post = knowledge.create_post(self.db, self.web_member, topic["id"], "Mine", "My post")
        with self.assertRaises(PermissionDenied):
            knowledge.update_post(self.db, self.platform_member, post, "Hijacked", "!")


class TodoTests(unittest.TestCase):
    def test_todos_are_private(self):
        db = make_db()
        ryan, emma = login(db, "Ryan Cole"), login(db, "Emma Walsh")
        todo = todos.add_todo(db, ryan, "Secret plan")
        self.assertNotIn("Secret plan", [t["text"] for t in todos.list_todos(db, emma)])
        with self.assertRaises(ServiceError):
            todos.delete_todo(db, emma, todo)


class AnalyticsTests(unittest.TestCase):
    """Analytics are pure functions of task rows, so we can feed them hand-made rows."""

    TODAY = date(2026, 6, 15)

    def task(self, status="todo", difficulty=3, due=None, completed=None, assignee=1, area="Backend"):
        return {"status": status, "difficulty": difficulty, "assignee_id": assignee, "area": area,
                "due_date": due, "completed_at": completed}

    def test_progress_is_weighted_by_difficulty(self):
        rows = [self.task("done", 4), self.task("todo", 1)]
        self.assertAlmostEqual(analytics.progress_of(rows, self.TODAY).pct, 0.8)

    def test_overdue_and_delivery(self):
        rows = [self.task("todo", due="2026-06-01"),                             # overdue
                self.task("done", due="2026-06-10", completed="2026-06-09"),     # on time
                self.task("done", due="2026-06-10", completed="2026-06-12")]     # late
        d = analytics.delivery_of(rows, self.TODAY)
        self.assertEqual((d.overdue, d.on_time, d.late), (1, 1, 1))

    def test_training_needs_hide_small_groups(self):
        late = dict(status="done", due="2026-06-01", completed="2026-06-05")
        rows = [self.task(area="Design", **late) for _ in range(2)]  # only 2 tasks: too few to report
        rows += [self.task(area="Testing", **late) for _ in range(3)]
        stats, hidden = analytics.training_needs(rows, self.TODAY)
        self.assertEqual([s.area for s in stats], ["Testing"])
        self.assertTrue(stats[0].flagged)
        self.assertEqual(hidden, 1)

    def test_resourcing_verdicts(self):
        due = (self.TODAY + timedelta(weeks=4)).isoformat()
        self.assertEqual(analytics._resourcing(2, 16, due, self.TODAY).label, "Well resourced")  # 1 week of work
        self.assertEqual(analytics._resourcing(1, 30, due, self.TODAY).label, "Tight")           # 3.75 weeks
        self.assertEqual(analytics._resourcing(1, 80, due, self.TODAY).label, "Under-resourced")  # 10 weeks

    def test_demo_data_tells_its_story(self):
        db = make_db()
        manager = login(db, "Morgan Hale")
        warehouse = next(p for p in org.visible_projects(db, manager) if p["name"] == "Warehouse Sync")
        self.assertEqual(analytics.project_resourcing(db, manager, warehouse["id"]).label, "Under-resourced")
        web = next(t for t in org.all_teams(db) if t["name"] == "Web")
        ryan = next(m for m in analytics.team_workload(db, manager, web["id"]) if m.user.name == "Ryan Cole")
        self.assertEqual(ryan.level[0], "Overloaded")
        flagged = [s.area for s in analytics.training_needs(analytics.company_tasks(db, manager))[0] if s.flagged]
        self.assertEqual(flagged, ["Testing"])

    def test_workload_is_sorted_by_name_not_by_load(self):
        db = make_db()
        manager = login(db, "Morgan Hale")
        for team in org.all_teams(db):
            names = [m.user.name for m in analytics.team_workload(db, manager, team["id"])]
            self.assertEqual(names, sorted(names))


if __name__ == "__main__":
    unittest.main()
