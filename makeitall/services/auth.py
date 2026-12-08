"""Registering and signing in (requirements 21-25)."""
from __future__ import annotations

import sqlite3

from .. import security
from . import ServiceError, User, clean


def register(db: sqlite3.Connection, email: str, name: str, password: str, confirm: str) -> User:
    """Create an employee account. New accounts are always plain employees;
    a manager promotes people to team leader (Team management > Assign leaders)."""
    email = security.normalise_email(email)
    name = clean(name, "Name", 80)
    problem = security.email_problem(email)
    if problem:
        raise ServiceError(problem)
    if password != confirm:
        raise ServiceError("The two passwords don't match.")
    problems = security.password_problems(password, email, name)
    if problems:
        raise ServiceError("Password needs " + ", ".join(problems) + ".")
    try:
        with db:  # `with conn:` = one transaction: commit on success, roll back on error
            cur = db.execute(
                "INSERT INTO users (email, name, role, password_hash) VALUES (?, ?, 'employee', ?)",
                (email, name, security.hash_password(password)),
            )
    except sqlite3.IntegrityError:
        # The UNIQUE constraint on users.email fired: requirement 24.
        raise ServiceError("An account with this email already exists.") from None
    return User(cur.lastrowid, email, name, "employee")


def sign_in(db: sqlite3.Connection, email: str, password: str) -> User:
    row = db.execute("SELECT * FROM users WHERE email = ?", (security.normalise_email(email),)).fetchone()
    # Always run one hash check, even for unknown emails (see security.dummy_hash),
    # and give the same message either way. Otherwise the sign-in form becomes a
    # tool for discovering who works here - exactly what requirement 26 warns about.
    stored = row["password_hash"] if row else security.dummy_hash()
    if not security.verify_password(password, stored) or row is None:
        raise ServiceError("Email or password is incorrect.")
    return User.from_row(row)


def change_password(db: sqlite3.Connection, user: User, current: str, new: str, confirm: str) -> None:
    sign_in(db, user.email, current)  # re-check the current password
    if new != confirm:
        raise ServiceError("The two passwords don't match.")
    problems = security.password_problems(new, user.email, user.name)
    if problems:
        raise ServiceError("Password needs " + ", ".join(problems) + ".")
    with db:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (security.hash_password(new), user.id))
