from app import models
from app.database import get_db
from app.main import app
from tests.conftest import EMAIL, PASSWORD

LOGIN = {"email": EMAIL, "password": PASSWORD}


def _db():
    return next(app.dependency_overrides[get_db]())


def test_data_endpoints_require_login(anon_client):
    requests = [
        ("get", "/visits"),
        ("post", "/visits"),
        ("get", "/visits/x"),
        ("put", "/visits/x"),
        ("delete", "/visits/x"),
        ("post", "/visits/x/resend-email"),
        ("get", "/visits/x/pdf"),
        ("post", "/photos?owner_type=room&owner_id=x"),
        ("get", "/uploads/x.jpg"),
        ("get", "/auth/me"),
    ]
    for method, url in requests:
        assert anon_client.request(method, url).status_code == 401, url
    assert anon_client.get("/health").status_code == 200


def test_login_sets_protected_cookie_and_logout_revokes_it(anon_client):
    r = anon_client.post("/auth/login", json={**LOGIN, "email": " Info@SnoeksWonen.nl "})
    assert r.json() == {"email": EMAIL}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    assert anon_client.get("/auth/me").status_code == 200

    token = anon_client.cookies["snoeks_session"]
    assert anon_client.post("/auth/logout").status_code == 204
    anon_client.cookies.set("snoeks_session", token)
    assert anon_client.get("/visits").status_code == 401


def test_wrong_credentials_then_rate_limit(anon_client):
    for body in ({**LOGIN, "password": "nope"}, {**LOGIN, "email": "who@example.com"}):
        assert anon_client.post("/auth/login", json=body).status_code == 401
    for _ in range(8):
        anon_client.post("/auth/login", json={**LOGIN, "password": "nope"})
    assert anon_client.post("/auth/login", json=LOGIN).status_code == 429


def test_expired_session_is_rejected(client):
    db = _db()
    db.query(models.AuthSession).update({"expires_at": models.utcnow()})
    db.commit()
    assert client.get("/visits").status_code == 401


def test_password_reset_signs_out_devices(client):
    from app.create_user import set_password

    assert set_password(_db(), EMAIL, "a-different-password") is False
    assert client.get("/visits").status_code == 401


def test_foreign_origin_cannot_change_data(client):
    url = "/visits/x/resend-email"
    assert client.post(url, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post(url, headers={"Origin": "http://localhost:5173"}).status_code != 403


def test_uploads_served_only_from_upload_dir(client, tmp_path):
    (tmp_path / "uploads").mkdir(exist_ok=True)
    (tmp_path / "uploads" / "a.jpg").write_bytes(b"img")
    assert client.get("/uploads/a.jpg").content == b"img"
    assert client.get("/uploads/..%2Ftest.db").status_code == 404
