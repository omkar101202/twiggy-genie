from fastapi.testclient import TestClient

from app.api.health import health_engine
from app.main import create_app


def test_health_reports_database_and_counts(seeded):
    app = create_app()
    app.dependency_overrides[health_engine] = lambda: seeded
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "restaurants": 120, "dishes": 3000}
