from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from app.db.models import Base
from app.db.seed import load_files, prepare, seed


def test_migration_matches_models(engine):
    with engine.connect() as c:
        diff = compare_metadata(MigrationContext.configure(c), Base.metadata)
    diff = [d for d in diff if not (d[0] == "remove_table" and d[1].name == "alembic_version")]
    assert diff == []


def test_check_constraints_match_models_exactly(engine):
    expected = {str(c.name) for t in Base.metadata.tables.values() for c in t.constraints
                if c.__class__.__name__ == "CheckConstraint"}
    with engine.connect() as c:
        actual = set(c.execute(text(
            "SELECT k.conname FROM pg_constraint k JOIN pg_namespace n ON n.oid = k.connamespace "
            "WHERE k.contype = 'c' AND n.nspname = current_schema()")).scalars())
    assert len(expected) == 48  # 45 from 0001 + cart_items quantity <= 20 from 0002 + notes <= 200 on carts, orders (0005)
    assert actual == expected, {"missing": sorted(expected - actual), "unexpected": sorted(actual - expected)}


def test_seed_counts_and_values(conn):
    assert conn.execute(text("SELECT count(*) FROM restaurants")).scalar() == 120
    assert conn.execute(text("SELECT count(*) FROM dishes")).scalar() == 3000
    assert conn.execute(text("SELECT count(*) FROM restaurants WHERE NOT is_open")).scalar() == 9
    row = conn.execute(text("SELECT name, price, allergens, inferred_allergens, allergens_known "
                            "FROM dishes WHERE id = 'D0001'")).one()
    assert row == ("Mysore Masala Dosa", 343, [], [], True)
    assert conn.execute(text("SELECT inferred_allergens FROM dishes WHERE name = 'Fish Fry' LIMIT 1")).scalar() == ["fish"]


def test_seed_is_rerunnable_and_leaves_user_data_alone(conn):
    conn.execute(text("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'x')"))
    conn.execute(text("UPDATE dishes SET price = 1 WHERE id = 'D0001'"))
    seed(conn, prepare(*load_files()))
    assert conn.execute(text("SELECT price FROM dishes WHERE id = 'D0001'")).scalar() == 343
    assert conn.execute(text("SELECT count(*) FROM users WHERE email = 'a@example.com'")).scalar() == 1
    assert conn.execute(text("SELECT count(*) FROM dishes")).scalar() == 3000
