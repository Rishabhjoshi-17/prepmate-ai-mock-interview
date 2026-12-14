"""Authentication, profile, and user isolation tests (TC1 & TC16)."""


def test_tc1_register_login_logout_and_profile(client):
    # Register
    reg = client.post(
        "/api/register",
        json={
            "full_name": "Aarav Sharma",
            "email": "aarav@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["email"] == "aarav@example.com"

    # Logout
    out = client.post("/api/logout")
    assert out.status_code == 200

    # Protected route should reject unauthenticated access
    unauth = client.get("/api/dashboard")
    assert unauth.status_code == 401

    # Login
    login = client.post(
        "/api/login",
        json={"email": "aarav@example.com", "password": "secret123"},
    )
    assert login.status_code == 200

    # TC16: Theme preference persistence via profile API
    upd = client.put(
        "/api/profile",
        json={"preferred_theme": "light", "target_role": "Data Analyst"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["user"]["preferred_theme"] == "light"
    assert upd.get_json()["user"]["target_role"] == "Data Analyst"


def test_user_record_isolation(client):
    # User A creates a session
    client.post(
        "/api/register",
        json={
            "full_name": "User A",
            "email": "usera@example.com",
            "password": "password1",
            "confirm_password": "password1",
        },
    )
    cfg = client.post(
        "/api/interview/configure",
        json={
            "job_role": "Data Analyst",
            "topics": ["SQL"],
            "difficulty": "Medium",
            "interview_type": "Technical",
            "total_questions": 5,
        },
    )
    sess_id = cfg.get_json()["session"]["id"]
    client.post("/api/logout")

    # User B registers and tries to read User A's session
    client.post(
        "/api/register",
        json={
            "full_name": "User B",
            "email": "userb@example.com",
            "password": "password2",
            "confirm_password": "password2",
        },
    )
    forbidden = client.get(f"/api/interview/session/{sess_id}")
    assert forbidden.status_code == 404
