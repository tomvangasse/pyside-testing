"""
Knowledge base: topics -> posts -> replies (requirements 16-20).

Everything is visible to all employees by default. A topic can be marked
*restricted* to a list of teams (requirement 20); then only those teams'
members, its creator and managers can see it - or even learn that it exists.
That rule lives in ONE SQL fragment (_VISIBLE) used by every query, so no
query can forget it.
"""
from __future__ import annotations

import sqlite3

from . import PermissionDenied, ServiceError, User, clean

# "?" placeholders, in order: is_manager, user_id, user_id
_VISIBLE = """(
    ? = 1 OR tp.restricted = 0 OR tp.created_by = ?
    OR tp.id IN (SELECT tt.topic_id FROM topic_teams tt
                 JOIN team_members m ON m.team_id = tt.team_id WHERE m.user_id = ?)
)"""


def _vis_args(actor: User) -> tuple:
    return (int(actor.is_manager), actor.id, actor.id)


# =============================================================================
# Topics
# =============================================================================
def visible_topics(db, actor: User) -> list:
    return db.execute(f"""
        SELECT tp.*, u.name AS creator_name,
               (SELECT COUNT(*) FROM posts p WHERE p.topic_id = tp.id) AS post_count
        FROM topics tp LEFT JOIN users u ON u.id = tp.created_by
        WHERE {_VISIBLE} ORDER BY tp.name""", _vis_args(actor)).fetchall()


def get_topic(db, actor: User, topic_id: int):
    row = db.execute(f"SELECT tp.* FROM topics tp WHERE tp.id = ? AND {_VISIBLE}",
                     (topic_id, *_vis_args(actor))).fetchone()
    if row is None:  # same message whether it doesn't exist or is hidden from you
        raise ServiceError("That topic doesn't exist or you don't have access to it.")
    return row


def topic_team_names(db, topic_id: int) -> list[str]:
    return [r[0] for r in db.execute(
        "SELECT t.name FROM teams t JOIN topic_teams tt ON tt.team_id = t.id WHERE tt.topic_id = ? ORDER BY t.name",
        (topic_id,))]


def topic_team_ids(db, topic_id: int) -> set:
    return {r[0] for r in db.execute("SELECT team_id FROM topic_teams WHERE topic_id = ?", (topic_id,))}


def save_topic(db, actor: User, topic_id: int | None, name: str, description: str = "",
               restricted: bool = False, team_ids=()) -> int:
    """Create (topic_id=None) or edit a topic. Any employee can create one;
    only its creator or a manager can edit it."""
    name = clean(name, "Topic name", 60)
    description = clean(description, "Description", 300, required=False)
    team_ids = set(team_ids) if restricted else set()
    if restricted and not team_ids:
        raise ServiceError("Choose at least one team that can see this restricted topic.")
    if topic_id is not None:
        topic = get_topic(db, actor, topic_id)
        if not (actor.is_manager or topic["created_by"] == actor.id):
            raise PermissionDenied("Only the topic's creator or a manager can change it.")
    try:
        with db:
            if topic_id is None:
                topic_id = db.execute(
                    "INSERT INTO topics (name, description, restricted, created_by) VALUES (?, ?, ?, ?)",
                    (name, description, int(restricted), actor.id)).lastrowid
            else:
                db.execute("UPDATE topics SET name = ?, description = ?, restricted = ? WHERE id = ?",
                           (name, description, int(restricted), topic_id))
                db.execute("DELETE FROM topic_teams WHERE topic_id = ?", (topic_id,))
            db.executemany("INSERT INTO topic_teams (topic_id, team_id) VALUES (?, ?)",
                           [(topic_id, t) for t in team_ids])
    except sqlite3.IntegrityError:
        raise ServiceError(f'A topic called "{name}" already exists.') from None
    return topic_id


def delete_topic(db, actor: User, topic_id: int) -> None:
    topic = get_topic(db, actor, topic_id)
    if not (actor.is_manager or topic["created_by"] == actor.id):
        raise PermissionDenied("Only the topic's creator or a manager can delete it.")
    with db:
        db.execute("DELETE FROM topics WHERE id = ?", (topic_id,))


# =============================================================================
# Posts and replies
# =============================================================================
_POST_SELECT = """
    SELECT p.*, u.name AS author_name, tp.name AS topic_name,
           (SELECT COUNT(*) FROM replies r WHERE r.post_id = p.id) AS reply_count
    FROM posts p JOIN topics tp ON tp.id = p.topic_id
    LEFT JOIN users u ON u.id = p.author_id
"""


def topic_posts(db, actor: User, topic_id: int) -> list:
    get_topic(db, actor, topic_id)
    return db.execute(_POST_SELECT + " WHERE p.topic_id = ? ORDER BY p.created_at DESC, p.id DESC",
                      (topic_id,)).fetchall()


def get_post(db, actor: User, post_id: int):
    row = db.execute(_POST_SELECT + f" WHERE p.id = ? AND {_VISIBLE}", (post_id, *_vis_args(actor))).fetchone()
    if row is None:
        raise ServiceError("That post doesn't exist or you don't have access to it.")
    return row


def search_posts(db, actor: User, query: str) -> list:
    """Posts whose title, body or replies mention `query`, across topics you can see."""
    query = query.strip()
    if not query:
        return []
    # In LIKE patterns % and _ are wildcards. Escape them so searching "100%" works.
    pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return db.execute(_POST_SELECT + f""" WHERE {_VISIBLE} AND (
            p.title LIKE ? ESCAPE '\\' OR p.body LIKE ? ESCAPE '\\'
            OR p.id IN (SELECT post_id FROM replies WHERE body LIKE ? ESCAPE '\\'))
        ORDER BY p.created_at DESC""", (*_vis_args(actor), pattern, pattern, pattern)).fetchall()


def create_post(db, actor: User, topic_id: int, title: str, body: str) -> int:
    get_topic(db, actor, topic_id)
    title = clean(title, "Title", 150)
    body = clean(body, "Post", 10000)
    with db:
        return db.execute("INSERT INTO posts (topic_id, author_id, title, body) VALUES (?, ?, ?, ?)",
                          (topic_id, actor.id, title, body)).lastrowid


def update_post(db, actor: User, post_id: int, title: str, body: str) -> None:
    post = get_post(db, actor, post_id)
    if post["author_id"] != actor.id:
        raise PermissionDenied("Only the author can edit a post.")
    title = clean(title, "Title", 150)
    body = clean(body, "Post", 10000)
    with db:
        db.execute("UPDATE posts SET title = ?, body = ? WHERE id = ?", (title, body, post_id))


def delete_post(db, actor: User, post_id: int) -> None:
    post = get_post(db, actor, post_id)
    if not (actor.is_manager or post["author_id"] == actor.id):
        raise PermissionDenied("Only the author or a manager can delete a post.")
    with db:
        db.execute("DELETE FROM posts WHERE id = ?", (post_id,))


def post_replies(db, actor: User, post_id: int) -> list:
    get_post(db, actor, post_id)
    return db.execute("""SELECT r.*, u.name AS author_name FROM replies r
                         LEFT JOIN users u ON u.id = r.author_id
                         WHERE r.post_id = ? ORDER BY r.created_at, r.id""", (post_id,)).fetchall()


def add_reply(db, actor: User, post_id: int, body: str) -> int:
    get_post(db, actor, post_id)
    body = clean(body, "Reply", 5000)
    with db:
        return db.execute("INSERT INTO replies (post_id, author_id, body) VALUES (?, ?, ?)",
                          (post_id, actor.id, body)).lastrowid


def delete_reply(db, actor: User, reply_id: int) -> None:
    row = db.execute("SELECT * FROM replies WHERE id = ?", (reply_id,)).fetchone()
    if row is None:
        raise ServiceError("That reply no longer exists.")
    get_post(db, actor, row["post_id"])
    if not (actor.is_manager or row["author_id"] == actor.id):
        raise PermissionDenied("Only the author or a manager can delete a reply.")
    with db:
        db.execute("DELETE FROM replies WHERE id = ?", (reply_id,))
