"""Performance report, PDF export, and page rendering tests (TC16, TC17, TC18)."""


def test_tc17_tc18_report_json_and_pdf_download(auth_client):
    cfg = auth_client.post(
        "/api/interview/configure",
        json={
            "job_role": "Web Developer",
            "topics": ["HTML5", "CSS3", "REST APIs"],
            "difficulty": "Medium",
            "interview_type": "Mixed",
            "total_questions": 5,
        },
    )
    sid = cfg.get_json()["session"]["id"]
    gen = auth_client.post("/api/interview/generate", json={"session_id": sid})
    for q in gen.get_json()["session"]["questions"]:
        auth_client.post(
            "/api/interview/submit-answer",
            json={
                "session_id": sid,
                "question_id": q["id"],
                "answer_text": (
                    "Semantic HTML improves accessibility and SEO. Flexbox is one-dimensional while Grid "
                    "is two-dimensional for rows and columns. REST APIs are stateless using resource URIs "
                    "and standard HTTP status codes."
                ),
            },
        )
    auth_client.post("/api/interview/complete", json={"session_id": sid})

    # Fetch structured report JSON
    rep_json = auth_client.get(f"/api/report/{sid}")
    assert rep_json.status_code == 200
    payload = rep_json.get_json()["report"]
    for section in (
        "candidate_info",
        "overall_summary",
        "question_wise",
        "topic_performance",
        "weak_topic_identification",
        "personalized_recommendations",
        "strength_analysis",
        "improvement_plan",
        "final_summary",
    ):
        assert section in payload

    # Download PDF and verify valid non-empty PDF stream
    pdf_resp = auth_client.get(f"/api/report/{sid}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF-")
    assert len(pdf_resp.data) > 1500

    # Verify HTML pages load cleanly
    for url in (
        "/",
        "/dashboard",
        "/configure",
        f"/results/{sid}",
        f"/report/{sid}",
        "/analytics",
        "/history",
        "/profile",
    ):
        page = auth_client.get(url)
        assert page.status_code == 200, f"Page {url} returned {page.status_code}"
