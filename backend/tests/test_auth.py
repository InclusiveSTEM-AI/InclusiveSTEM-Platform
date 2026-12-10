from conftest import PASSWORD


def signup(client, email="a@test.example", pw=PASSWORD, **extra):
    return client.post("/api/auth/signup", json={"email": email, "password": pw, "display_name": "A", **extra})


def test_signup_login_me_logout(client):
    r = signup(client)
    assert r.status_code == 201 and r.json()["user"]["role"] == "student"
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.get("/api/auth/me", headers=h).json()["email"] == "a@test.example"
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401   # token really revoked


def test_password_is_hashed_not_plaintext(client):
    signup(client)
    from inclusive import models
    from inclusive.db import SessionLocal
    db = SessionLocal()
    u = db.query(models.User).first()
    assert PASSWORD not in u.password_hash and u.password_hash.startswith("pbkdf2_sha256$")
    db.close()


def test_signup_cannot_choose_role(client):
    r = signup(client, role="admin")
    assert r.json()["user"]["role"] == "student"


def test_weak_password_duplicate_and_bad_email(client):
    assert signup(client, pw="short").status_code == 422
    assert signup(client, pw="alllowercase1").status_code == 422
    assert signup(client, email="not-an-email").status_code == 422
    assert signup(client).status_code == 201
    assert signup(client).status_code == 409


def test_wrong_password_and_throttle(client):
    signup(client)
    for _ in range(8):
        assert client.post("/api/auth/login", json={"email": "a@test.example", "password": "Wrong-pass-1"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@test.example", "password": PASSWORD}).status_code == 429


def test_protected_routes_need_token(client):
    for path in ("/api/documents", "/api/student/dashboard", "/api/accessibility/profile", "/api/auth/me"):
        assert client.get(path).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_health_is_public_and_minimal(client):
    d = client.get("/api/health").json()
    assert d["status"] == "ok" and "models" not in d


def test_signup_can_be_disabled_by_admin(client, make_user):
    admin = make_user("admin")
    assert client.patch("/api/admin/config", json={"allow_signup": False}, headers=admin).status_code == 200
    assert signup(client, email="late@test.example").status_code == 403
    client.patch("/api/admin/config", json={"allow_signup": True}, headers=admin)


def test_password_change(client):
    h = {"Authorization": "Bearer " + signup(client).json()["token"]}
    assert client.patch("/api/auth/me", json={"current_password": "bad", "new_password": "New-Pass-456"}, headers=h).status_code == 403
    assert client.patch("/api/auth/me", json={"current_password": PASSWORD, "new_password": "New-Pass-456"}, headers=h).status_code == 200
    assert client.post("/api/auth/login", json={"email": "a@test.example", "password": "New-Pass-456"}).status_code == 200
