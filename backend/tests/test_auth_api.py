def test_register_login_and_me(client):
    email = "api-test@codetutor.ai"
    client.post("/api/auth/register", json={"name": "Tester", "email": email, "password": "password12"})
    login = client.post("/api/auth/login", json={"email": email, "password": "password12"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["role"] == "student"


def test_admin_cannot_use_workspace(client):
    login = client.post("/api/auth/login", json={"email": "admin@codetutor.ai", "password": "Admin1234"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    res = client.post(
        "/api/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Nope", "language": "python"},
    )
    assert res.status_code == 403


def test_student_session_isolation(client):
    a = client.post("/api/auth/register", json={"name": "Alice", "email": "iso-a@codetutor.ai", "password": "password12"})
    b = client.post("/api/auth/register", json={"name": "Bobby", "email": "iso-b@codetutor.ai", "password": "password12"})
    assert a.status_code in (200, 400)
    assert b.status_code in (200, 400)
    ta = client.post("/api/auth/login", json={"email": "iso-a@codetutor.ai", "password": "password12"}).json()[
        "access_token"
    ]
    tb = client.post("/api/auth/login", json={"email": "iso-b@codetutor.ai", "password": "password12"}).json()[
        "access_token"
    ]
    created = client.post(
        "/api/sessions",
        headers={"Authorization": f"Bearer {ta}"},
        json={"title": "A session", "language": "python", "source_code": "print(1)"},
    )
    sid = created.json()["id"]
    other = client.get(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {tb}"})
    assert other.status_code == 404


def test_user_agents_crud_and_isolation(client):
    client.post("/api/auth/register", json={"name": "AgentA", "email": "ag-a@codetutor.ai", "password": "password12"})
    client.post("/api/auth/register", json={"name": "AgentB", "email": "ag-b@codetutor.ai", "password": "password12"})
    ta = client.post("/api/auth/login", json={"email": "ag-a@codetutor.ai", "password": "password12"}).json()["access_token"]
    tb = client.post("/api/auth/login", json={"email": "ag-b@codetutor.ai", "password": "password12"}).json()["access_token"]

    # Reject local URL
    bad = client.post(
        "/api/agents",
        headers={"Authorization": f"Bearer {ta}"},
        json={
            "name": "Local",
            "provider_type": "ollama",
            "base_url": "http://127.0.0.1:11434",
            "model": "qwen2.5-coder:1.5b",
            "api_key": "none",
        },
    )
    assert bad.status_code == 400

    # Create valid online agent
    created = client.post(
        "/api/agents",
        headers={"Authorization": f"Bearer {ta}"},
        json={
            "name": "My Groq",
            "provider_type": "openai",
            "base_url": "https://api.groq.com/openai/v1",
            "model": "llama-3.3-70b-versatile",
            "api_key": "gsk_supersecret1234",
        },
    )
    assert created.status_code == 200
    data = created.json()
    assert data["has_api_key"] is True
    assert "supersecret" not in data["api_key_preview"]
    aid = data["id"]

    # User B cannot delete User A's agent
    del_b = client.delete(f"/api/agents/{aid}", headers={"Authorization": f"Bearer {tb}"})
    assert del_b.status_code == 404

    # User A can delete own agent
    del_a = client.delete(f"/api/agents/{aid}", headers={"Authorization": f"Bearer {ta}"})
    assert del_a.status_code == 200
