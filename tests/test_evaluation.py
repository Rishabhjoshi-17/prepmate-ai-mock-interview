"""Answer evaluation rubric, weak-topic detection, and history tests (TC4-TC11)."""

from services.answer_evaluator import evaluate_candidate_answer
from services.scoring import compute_final_score


def test_rubric_weight_formula():
    final_score, breakdown = compute_final_score(8.0, 9.0, 7.0, 6.0)
    expected = round(8.0 * 0.40 + 9.0 * 0.25 + 7.0 * 0.20 + 6.0 * 0.15, 2)
    assert final_score == expected
    assert breakdown["final_score"] == expected


def test_tc4_tc5_tc6_answer_quality_tiers():
    q_text = "What are SQL subqueries, and how does a correlated subquery differ from a standard nested subquery?"
    exp_ans = (
        "A subquery is a nested SELECT query embedded inside an outer SQL query such as SELECT, FROM, or WHERE "
        "to provide intermediate results. A standard nested subquery executes once independently of the outer query, "
        "whereas a correlated subquery references columns from the outer query and re-executes once for every candidate row."
    )
    concepts = [
        "nested query",
        "inner and outer query",
        "correlated subquery",
        "references outer column",
        "row by row execution",
    ]

    # TC4: Strong technically correct answer
    good = evaluate_candidate_answer(
        q_text,
        exp_ans,
        concepts,
        "A SQL subquery is a nested query placed inside an inner and outer query block. "
        "Unlike a standard subquery that runs once, a correlated subquery references outer column values "
        "and performs row by row execution for each row evaluated by the outer query.",
        topic="SQL",
        job_role="Data Analyst",
    )
    assert good["final_score"] >= 7.5

    # TC5: Incorrect / unknown answer
    bad = evaluate_candidate_answer(
        q_text,
        exp_ans,
        concepts,
        "I don't know, maybe it is used to style HTML tables with CSS colors.",
        topic="SQL",
        job_role="Data Analyst",
    )
    assert bad["final_score"] <= 3.5
    assert len(bad["missing_concepts"]) >= 1

    # TC6: Partially correct answer
    partial = evaluate_candidate_answer(
        q_text,
        exp_ans,
        concepts,
        "A subquery is a nested query written inside another SQL query to filter data.",
        topic="SQL",
        job_role="Data Analyst",
    )
    assert 3.5 < partial["final_score"] < 7.8


def test_tc7_to_tc11_full_session_weak_topic_and_history(auth_client):
    # Session 1: Good on Python, poor on SQL Subqueries -> Weak Topic Identification
    cfg1 = auth_client.post(
        "/api/interview/configure",
        json={
            "job_role": "Data Analyst",
            "topics": ["Python", "SQL Subqueries"],
            "difficulty": "Medium",
            "interview_type": "Technical",
            "total_questions": 5,
        },
    )
    sid1 = cfg1.get_json()["session"]["id"]
    gen1 = auth_client.post("/api/interview/generate", json={"session_id": sid1})
    q_list1 = gen1.get_json()["session"]["questions"]

    for q in q_list1:
        if "sql" in q["topic"].lower():
            ans_text = "I do not know this topic."
        else:
            ans_text = (
                "Python lists are mutable sequences with square brackets while tuples are immutable "
                "sequences with parentheses that save memory and can be dictionary keys; generators "
                "use lazy evaluation for memory efficiency on large datasets."
            )
        sub = auth_client.post(
            "/api/interview/submit-answer",
            json={"session_id": sid1, "question_id": q["id"], "answer_text": ans_text},
        )
        assert sub.status_code == 200

    comp1 = auth_client.post("/api/interview/complete", json={"session_id": sid1})
    assert comp1.status_code == 200
    report1 = comp1.get_json()["report"]
    weak_names = [w["topic"] for w in report1["weak_topic_identification"]]
    assert "SQL Subqueries" in weak_names

    # Session 2: Second interview must NOT overwrite Session 1 (TC9 & TC11)
    cfg2 = auth_client.post(
        "/api/interview/configure",
        json={
            "job_role": "Python Developer",
            "topics": ["OOPs"],
            "difficulty": "Easy",
            "interview_type": "Conceptual",
            "total_questions": 5,
        },
    )
    sid2 = cfg2.get_json()["session"]["id"]
    gen2 = auth_client.post("/api/interview/generate", json={"session_id": sid2})
    for q in gen2.get_json()["session"]["questions"]:
        auth_client.post(
            "/api/interview/submit-answer",
            json={
                "session_id": sid2,
                "question_id": q["id"],
                "answer_text": (
                    "Encapsulation handles data hiding, abstraction exposes essential interfaces, "
                    "inheritance enables code reuse across classes, and polymorphism allows method overriding."
                ),
            },
        )
    comp2 = auth_client.post("/api/interview/complete", json={"session_id": sid2})
    assert comp2.status_code == 200

    # TC10: Dashboard aggregates both sessions & history retains both
    dash = auth_client.get("/api/dashboard").get_json()
    assert dash["summary"]["total_interviews"] == 2
    assert len(dash["score_trends"]) == 2

    hist = auth_client.get("/api/history").get_json()["history"]
    assert len(hist) == 2
    assert {h["id"] for h in hist} == {sid1, sid2}
