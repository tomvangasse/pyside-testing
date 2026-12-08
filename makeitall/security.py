"""
Password hashing and account validation (requirements 21-25).

NEVER store passwords. Store a *hash*: a one-way fingerprint you can check a
guess against but can't turn back into the password. Three details matter:

  1. A random SALT per password, so two people with the same password get
     different hashes and precomputed "rainbow tables" are useless.
  2. A deliberately SLOW hash (PBKDF2 with hundreds of thousands of rounds), so
     an attacker who steals the database can only try a few guesses per second
     per CPU core instead of billions. Plain SHA-256 is far too fast for this.
  3. A CONSTANT-TIME comparison (hmac.compare_digest), so how long the check
     takes doesn't leak how many leading characters of the hash matched.

The stored string records the algorithm and round count, so ITERATIONS can be
raised later without breaking existing accounts.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

from .config import COMPANY_DOMAIN

ITERATIONS = 240_000  # tests lower this so they run fast; stored hashes remember their own count
ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algorithm != ALGORITHM:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds))
    return hmac.compare_digest(digest.hex(), digest_hex)


# A hash of nothing in particular. Checking a password against it when the email
# doesn't exist makes a failed login take the same time either way, so an
# attacker can't time the response to find out which emails have accounts.
_DUMMY_HASH = None


def dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(os.urandom(8).hex())
    return _DUMMY_HASH


# ---- validation ---------------------------------------------------------------------
_EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
MIN_PASSWORD_LENGTH = 10


def normalise_email(email: str) -> str:
    """Emails are case-insensitive in practice: store and compare them lower-cased."""
    return email.strip().lower()


def email_problem(email: str) -> str | None:
    """None if the email is acceptable as a username, else a message for the user."""
    email = normalise_email(email)
    if not _EMAIL_RE.match(email):
        return "Enter a valid email address."
    if not email.endswith("@" + COMPANY_DOMAIN):
        return f"Use your staff email address (ending @{COMPANY_DOMAIN})."
    return None


def password_problems(password: str, email: str = "", name: str = "") -> list[str]:
    """Every rule the password breaks (empty list = strong enough).

    Returning ALL problems at once is kinder than making the user fix them one by one.
    """
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"at least {MIN_PASSWORD_LENGTH} characters")
    if not re.search(r"[a-z]", password):
        problems.append("a lowercase letter")
    if not re.search(r"[A-Z]", password):
        problems.append("an uppercase letter")
    if not re.search(r"\d", password):
        problems.append("a number")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("a symbol")
    lowered = password.lower()
    local_part = normalise_email(email).split("@")[0]
    personal = [local_part] + name.lower().split()
    if any(len(word) >= 3 and word in lowered for word in personal):
        problems.append("nothing from your name or email")
    return problems
