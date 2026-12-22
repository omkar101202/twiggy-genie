"""Removing old eval users. Only the command in app/db/cleanup_eval_users.py calls this; it never runs by itself.

Deletes users with is_eval = true created more than `days` days ago, with their orders, confirmations,
carts, tokens, sessions, profile and chats. Real users are never touched.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session as Db

_OLD = "SELECT id FROM users WHERE is_eval AND created_at < now() - make_interval(days => :days)"


def delete_old_eval_users(db: Db, days: int, dry_run: bool = False) -> dict:
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise ValueError("days must be a whole number, at least 1")
    p = {"days": days}
    counts = {
        "users": db.execute(text(f"SELECT count(*) FROM ({_OLD}) u"), p).scalar_one(),
        "orders": db.execute(text(f"SELECT count(*) FROM orders WHERE user_id IN ({_OLD})"), p).scalar_one(),
        "tokens": db.execute(text(f"SELECT count(*) FROM api_tokens WHERE user_id IN ({_OLD})"), p).scalar_one(),
    }
    if dry_run or counts["users"] == 0:
        return {**counts, "deleted": False}
    # Orders block deleting a user, and level-2 confirmations block deleting their parent, so go in order.
    db.execute(text(f"DELETE FROM orders WHERE user_id IN ({_OLD})"), p)  # order items go with them
    db.execute(text(f"DELETE FROM confirmations WHERE parent_id IS NOT NULL AND user_id IN ({_OLD})"), p)
    db.execute(text(f"DELETE FROM confirmations WHERE user_id IN ({_OLD})"), p)
    # The rest (carts and items, tokens, sessions, profile, chats) is removed by ON DELETE CASCADE.
    db.execute(text(f"DELETE FROM users WHERE id IN ({_OLD})"), p)
    return {**counts, "deleted": True}
