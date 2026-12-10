import pytest

# (method, path, roles allowed)
MATRIX = [
    ("GET", "/api/admin/users", {"admin"}), ("GET", "/api/admin/system", {"admin"}), ("GET", "/api/admin/errors", {"admin"}),
    ("GET", "/api/review/queue", {"reviewer", "admin"}), ("GET", "/api/review/stats", {"reviewer", "admin"}),
    ("GET", "/api/teacher/courses", {"teacher", "admin"}),
    ("GET", "/api/research/metrics", {"admin", "teacher", "reviewer"}),
]


@pytest.mark.parametrize("method,path,allowed", MATRIX)
def test_role_matrix(client, make_user, method, path, allowed):
    for role in ("student", "teacher", "reviewer", "admin"):
        h = make_user(role)
        code = client.request(method, path, headers=h).status_code
        if role in allowed:
            assert code == 200, (role, path, code)
        else:
            assert code == 403, (role, path, code)


def test_only_admin_can_change_roles_and_import_evaluation(client, make_user):
    s, a = make_user("student"), make_user("admin")
    assert client.post("/api/admin/users", json={"email": "x@t.example", "display_name": "X", "password": "Abcdefg-123", "role": "admin"}, headers=s).status_code == 403
    assert client.post("/api/research/evaluation/import", json={"results": [{"group": "ocr", "metric": "cer", "value": .1}]}, headers=s).status_code == 403
    assert client.post("/api/admin/users", json={"email": "x@t.example", "display_name": "X", "password": "Abcdefg-123", "role": "reviewer"}, headers=a).status_code == 201


def test_role_change_takes_effect_immediately(client, make_user):
    a = make_user("admin")
    s = make_user("student", "promote@test.example")
    uid = next(u["id"] for u in client.get("/api/admin/users", headers=a).json() if u["email"] == "promote@test.example")
    assert client.get("/api/review/queue", headers=s).status_code == 403
    client.patch(f"/api/admin/users/{uid}", json={"role": "reviewer"}, headers=a)
    assert client.get("/api/review/queue", headers=s).status_code == 401   # old session revoked
    r = client.post("/api/auth/login", json={"email": "promote@test.example", "password": "Test-Pass-123"}).json()
    assert client.get("/api/review/queue", headers={"Authorization": "Bearer " + r["token"]}).status_code == 200


def test_admin_cannot_lock_themselves_out(client, make_user):
    a = make_user("admin")
    me = client.get("/api/auth/me", headers=a).json()["id"]
    assert client.patch(f"/api/admin/users/{me}", json={"role": "student"}, headers=a).status_code == 409
    assert client.patch(f"/api/admin/users/{me}", json={"is_active": False}, headers=a).status_code == 409


def test_deactivated_user_loses_access(client, make_user):
    a = make_user("admin"); s = make_user("student", "gone@test.example")
    uid = next(u["id"] for u in client.get("/api/admin/users", headers=a).json() if u["email"] == "gone@test.example")
    client.patch(f"/api/admin/users/{uid}", json={"is_active": False}, headers=a)
    assert client.get("/api/auth/me", headers=s).status_code == 401
    assert client.post("/api/auth/login", json={"email": "gone@test.example", "password": "Test-Pass-123"}).status_code == 401


def test_student_cannot_see_other_students_documents(client, make_user):
    from conftest import sample_pdf, upload
    s1, s2 = make_user("student"), make_user("student")
    d = upload(client, s1, sample_pdf()).json()["id"]
    assert client.get(f"/api/documents/{d}", headers=s1).status_code == 200
    assert client.get(f"/api/documents/{d}", headers=s2).status_code == 404
    assert d not in [x["id"] for x in client.get("/api/documents", headers=s2).json()]
    assert client.post("/api/tutor", json={"doc_id": d, "question": "x"}, headers=s2).status_code == 404
    assert client.get(f"/api/documents/{d}/report", headers=s2).status_code == 404
    # reviewers and admins can inspect any document
    assert client.get(f"/api/documents/{d}", headers=make_user("reviewer")).status_code == 200
