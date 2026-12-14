"""Interview configuration, dynamic topics, custom roles, and fallback tests (TC2, TC3, TC12-TC15)."""


def test_tc2_tc3_configure_and_generate_data_analyst_sql(auth_client):
    cfg = auth_client.post(
        "/api/interview/configure",
        json={
            "job_role": "Data Analyst",
            "topics": ["SQL"],
            "difficulty": "Medium",
            "interview_type": "Technical",
            "total_questions": 5,
        },
    )
    assert cfg.status_code == 201
    session_id = cfg.get_json()["session"]["id"]

    gen = auth_client.post("/api/interview/generate", json={"session_id": session_id})
    assert gen.status_code == 200
    questions = gen.get_json()["session"]["questions"]
    assert len(questions) == 5
    # Ensure distinct questions and expected answer hidden prior to submission
    texts = {q["question_text"] for q in questions}
    assert len(texts) == 5
    for q in questions:
        assert "expected_answer" not in q


def test_tc13_tc14_tc15_custom_job_role_and_custom_topics(auth_client):
    custom_role = "Quantum Cryptography Researcher"
    topics_res = auth_client.post("/api/interview/topics", json={"job_role": custom_role})
    assert topics_res.status_code == 200
    topics = topics_res.get_json()["topics"]
    assert len(topics) >= 6

    # Validate custom topic addition
    val_ok = auth_client.post(
        "/api/interview/validate-topic",
        json={"job_role": custom_role, "topic": "Post-Quantum Lattice Encryption"},
    )
    assert val_ok.status_code == 200
    assert val_ok.get_json()["is_valid"] is True

    # Configure and generate questions for the completely custom role + custom topic
    cfg = auth_client.post(
        "/api/interview/configure",
        json={
            "job_role": custom_role,
            "topics": [topics[0], "Post-Quantum Lattice Encryption"],
            "custom_topics": ["Post-Quantum Lattice Encryption"],
            "difficulty": "Hard",
            "interview_type": "Mixed",
            "total_questions": 5,
        },
    )
    assert cfg.status_code == 201
    sid = cfg.get_json()["session"]["id"]

    gen = auth_client.post("/api/interview/generate", json={"session_id": sid})
    assert gen.status_code == 200
    assert len(gen.get_json()["session"]["questions"]) == 5


def test_tc12_ai_unavailability_graceful_fallback(app, auth_client, monkeypatch):
    # Force live mode with a bogus key and simulated network error
    app.config["AI_PROVIDER"] = "openai"
    app.config["OPENAI_API_KEY"] = "sk-invalid-test-key"

    def raise_conn(*args, **kwargs):
        import requests
        raise requests.ConnectionError("Simulated network outage")

    monkeypatch.setattr("services.ai_service.requests.post", raise_conn)

    topics_res = auth_client.post("/api/interview/topics", json={"job_role": "Python Developer"})
    assert topics_res.status_code == 200
    assert topics_res.get_json()["source"] == "local"
    assert len(topics_res.get_json()["topics"]) >= 6
