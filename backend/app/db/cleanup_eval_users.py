"""Deletes eval users older than 7 days (EVAL_USER_MAX_AGE_DAYS) with their carts, orders and tokens.
Never runs by itself: run it by hand when the test users pile up.

    cd backend
    .venv\\Scripts\\python.exe -m app.db.cleanup_eval_users --dry-run    # only count
    .venv\\Scripts\\python.exe -m app.db.cleanup_eval_users              # delete
    .venv\\Scripts\\python.exe -m app.db.cleanup_eval_users --days 14
"""
import argparse
import sys

from sqlalchemy.orm import Session


def main(argv: list[str] | None = None) -> int:
    from app.core.settings import get_settings
    from app.db.session import make_engine
    from app.services.cleanup import delete_old_eval_users

    settings = get_settings()
    parser = argparse.ArgumentParser(description="Delete old eval users and everything they own.")
    parser.add_argument("--days", type=int, default=settings.eval_user_max_age_days,
                        help="delete eval users created more than this many days ago (default %(default)s)")
    parser.add_argument("--dry-run", action="store_true", help="only count, delete nothing")
    args = parser.parse_args(argv)
    if args.days < 1:
        print("--days must be at least 1")
        return 2

    engine = make_engine(settings.migration_url)
    try:
        with Session(engine) as db, db.begin():
            result = delete_old_eval_users(db, args.days, dry_run=args.dry_run)
    finally:
        engine.dispose()
    verb = "Would delete" if args.dry_run else "Deleted" if result["deleted"] else "Nothing to delete:"
    print(f"{verb} {result['users']} eval users older than {args.days} days, "
          f"with {result['orders']} orders and {result['tokens']} tokens.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
