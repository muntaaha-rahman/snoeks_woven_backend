import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.create_user import set_password
from app.database import Base, get_db
from app.main import app
from app.routers.auth import _failures

EMAIL = "info@snoekswonen.nl"
PASSWORD = "correct-horse-battery"


@pytest.fixture()
def anon_client(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr("app.config.settings.auth_cookie_secure", True)
    _failures.clear()
    with TestingSessionLocal() as db:
        set_password(db, EMAIL, PASSWORD)

    try:
        yield TestClient(app, base_url="https://testserver")
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def client(anon_client):
    """A signed-in client."""
    r = anon_client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 200
    return anon_client
