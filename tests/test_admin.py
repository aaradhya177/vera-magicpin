from tests.test_contract import base_contexts


def test_admin_authentication_and_csrf(client):
    assert client.get("/api/admin/overview").status_code == 401
    assert client.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    login = client.post("/api/admin/login", json={"username": "admin", "password": "test-password"})
    assert login.status_code == 200
    assert client.get("/api/admin/overview").status_code == 200
    assert client.post("/api/admin/evaluations", json={"scenario": "warmup"}).status_code == 403
    csrf = login.json()["csrf_token"]
    evaluation = client.post("/api/admin/evaluations", headers={"x-csrf-token": csrf}, json={"scenario": "warmup"})
    assert evaluation.status_code == 200


def test_admin_context_explorer(client):
    base_contexts(client)
    login = client.post("/api/admin/login", json={"username": "admin", "password": "test-password"})
    contexts = client.get("/api/admin/contexts?scope=merchant&search=m1")
    assert contexts.status_code == 200
    assert contexts.json()["items"][0]["context_id"] == "m1"

