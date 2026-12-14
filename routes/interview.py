"""Interview configuration, dynamic topic generation, question generation, and live Q&A routes."""

import json
from datetime import datetime, timezone
from flask import Blueprint, jsonify, redirect, render_template, request, url_for

from models import db
from models.interview import CandidateAnswer, InterviewQuestion, InterviewSession, InterviewTopic
from models.performance import TopicPerformance
from routes.auth import api_login_required, get_current_user, login_required
from services.answer_evaluator import evaluate_candidate_answer
from services.question_generator import generate_interview_questions
from services.recommendation import refresh_user_performance_and_recommendations
from services.report_generator import build_and_save_report
from services.topic_generator import (
    POPULAR_ROLE_SUGGESTIONS,
    generate_topics_for_role,
    validate_topic_relevance,
)

interview_bp = Blueprint("interview", __name__)

VALID_DIFFICULTIES = {"Beginner", "Easy", "Medium", "Hard", "Advanced"}
VALID_TYPES = {"Technical", "Conceptual", "Mixed"}
VALID_COUNTS = {5, 10, 15}


# --- Page Routes ---

@interview_bp.route("/configure")
@login_required
def configure_page():
    user = get_current_user()
    weak_topics = (
        TopicPerformance.query.filter_by(user_id=user.id, performance_status="Weak")
        .order_by(TopicPerformance.average_percentage.asc())
        .all()
    )
    return render_template(
        "configure.html",
        user=user,
        popular_roles=POPULAR_ROLE_SUGGESTIONS,
        weak_topics=[w.to_dict() for w in weak_topics],
    )


@interview_bp.route("/interview/<int:session_id>")
@login_required
def interview_page(session_id: int):
    user = get_current_user()
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return redirect(url_for("dashboard.dashboard_page"))
    if sess.status == "completed":
        return redirect(url_for("dashboard.results_page", session_id=sess.id))
    return render_template("interview.html", user=user, interview_session=sess)


# --- REST API Endpoints ---

@interview_bp.route("/api/interview/role-suggestions", methods=["GET"])
@api_login_required
def api_role_suggestions(user):
    query = (request.args.get("q") or "").strip().lower()
    if query:
        matches = [r for r in POPULAR_ROLE_SUGGESTIONS if query in r.lower()]
    else:
        matches = POPULAR_ROLE_SUGGESTIONS
    return jsonify({"roles": matches}), 200


@interview_bp.route("/api/interview/topics", methods=["POST"])
@api_login_required
def api_generate_topics(user):
    data = request.get_json(silent=True) or {}
    job_role = (data.get("job_role") or "").strip()
    exclude = data.get("exclude") or []

    if len(job_role) < 2:
        return jsonify({"error": "Please enter a job role (at least 2 characters)."}), 400

    result = generate_topics_for_role(job_role, exclude=exclude)
    return jsonify(result), 200


@interview_bp.route("/api/interview/validate-topic", methods=["POST"])
@api_login_required
def api_validate_topic(user):
    data = request.get_json(silent=True) or {}
    job_role = (data.get("job_role") or "").strip()
    topic = (data.get("topic") or "").strip()

    if not job_role:
        return jsonify({"error": "Enter a job role before adding topics."}), 400
    validation = validate_topic_relevance(job_role, topic)
    status_code = 200 if validation["is_valid"] else 400
    return jsonify(validation), status_code


@interview_bp.route("/api/interview/configure", methods=["POST"])
@api_login_required
def api_configure_interview(user):
    data = request.get_json(silent=True) or {}
    job_role = (data.get("job_role") or "").strip()
    raw_topics = data.get("topics") or []
    custom_topics = {t.strip().lower() for t in (data.get("custom_topics") or []) if isinstance(t, str)}
    difficulty = (data.get("difficulty") or "Medium").strip().title()
    interview_type = (data.get("interview_type") or "Mixed").strip().title()
    focus_weak = bool(data.get("focus_weak_topics", False))

    try:
        total_questions = int(data.get("total_questions", 5))
    except (TypeError, ValueError):
        total_questions = 5

    try:
        duration_minutes = int(data.get("duration_minutes", total_questions * 3))
    except (TypeError, ValueError):
        duration_minutes = total_questions * 3

    # Normalize e.g. "Technical Interview" -> "Technical"
    for candidate_type in VALID_TYPES:
        if candidate_type.lower() in interview_type.lower():
            interview_type = candidate_type
            break

    if len(job_role) < 2:
        return jsonify({"error": "Job role is required."}), 400
    if not isinstance(raw_topics, list) or len([t for t in raw_topics if str(t).strip()]) == 0:
        return jsonify({"error": "Select or add at least one interview topic."}), 400
    if difficulty not in VALID_DIFFICULTIES:
        return jsonify({"error": f"Invalid difficulty. Choose from: {', '.join(sorted(VALID_DIFFICULTIES))}."}), 400
    if interview_type not in VALID_TYPES:
        return jsonify({"error": f"Invalid interview type. Choose from: {', '.join(sorted(VALID_TYPES))}."}), 400
    if total_questions not in VALID_COUNTS:
        return jsonify({"error": "Number of questions must be 5, 10, or 15."}), 400

    clean_topics = []
    seen = set()
    for t in raw_topics:
        t_str = str(t).strip()
        if t_str and t_str.lower() not in seen:
            seen.add(t_str.lower())
            clean_topics.append(t_str)

    sess = InterviewSession(
        user_id=user.id,
        job_role=job_role,
        difficulty=difficulty,
        interview_type=interview_type,
        total_questions=total_questions,
        duration_minutes=duration_minutes,
        focus_weak_topics=focus_weak,
        status="configured",
    )
    db.session.add(sess)
    db.session.flush()

    for t_name in clean_topics:
        db.session.add(
            InterviewTopic(
                session_id=sess.id,
                topic_name=t_name,
                is_custom=(t_name.lower() in custom_topics),
            )
        )
    db.session.commit()

    return jsonify({"message": "Interview configured.", "session": sess.to_dict()}), 201


@interview_bp.route("/api/interview/generate", methods=["POST"])
@api_login_required
def api_generate_questions(user):
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")

    if not session_id:
        return jsonify({"error": "session_id is required."}), 400

    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    if sess.questions:
        return jsonify({"message": "Questions already generated.", "session": sess.to_dict(include_questions=True)}), 200

    topics = [t.topic_name for t in sess.topics]
    weak_topic_names = []
    if sess.focus_weak_topics:
        weak_rows = TopicPerformance.query.filter_by(user_id=user.id, performance_status="Weak").all()
        weak_topic_names = [w.topic for w in weak_rows]

    gen_result = generate_interview_questions(
        job_role=sess.job_role,
        topics=topics,
        difficulty=sess.difficulty,
        interview_type=sess.interview_type,
        total_questions=sess.total_questions,
        weak_topics=weak_topic_names,
    )

    sess.ai_mode_used = gen_result["ai_mode_used"]
    sess.status = "in_progress"

    for idx, q in enumerate(gen_result["questions"], start=1):
        db.session.add(
            InterviewQuestion(
                session_id=sess.id,
                question_order=idx,
                question_text=q["question_text"],
                expected_answer=q["expected_answer"],
                key_concepts=json.dumps(q.get("key_concepts", [])),
                topic=q["topic"],
                difficulty=q["difficulty"],
                question_source=q.get("question_source", "local_bank"),
            )
        )
    db.session.commit()

    return jsonify({"message": "Questions generated.", "session": sess.to_dict(include_questions=True)}), 200


@interview_bp.route("/api/interview/session/<int:session_id>", methods=["GET"])
@api_login_required
def api_get_session(user, session_id: int):
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    payload = sess.to_dict()
    questions_data = []
    for q in sess.questions:
        # Reveal expected answer ONLY after candidate has submitted an answer
        questions_data.append(q.to_dict(include_expected=(q.answer is not None)))
    payload["questions"] = questions_data
    return jsonify({"session": payload}), 200


@interview_bp.route("/api/interview/submit-answer", methods=["POST"])
@api_login_required
def api_submit_answer(user):
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    question_id = data.get("question_id")
    answer_text = (data.get("answer_text") or "").strip()

    if not session_id or not question_id:
        return jsonify({"error": "session_id and question_id are required."}), 400
    if not answer_text:
        return jsonify({"error": "Please write an answer before submitting."}), 400

    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    question = InterviewQuestion.query.filter_by(id=question_id, session_id=sess.id).first()
    if not question:
        return jsonify({"error": "Question not found in this session."}), 404

    eval_result = evaluate_candidate_answer(
        question_text=question.question_text,
        expected_answer=question.expected_answer,
        key_concepts=question.get_key_concepts(),
        candidate_answer=answer_text,
        topic=question.topic,
        job_role=sess.job_role,
        difficulty=question.difficulty,
    )

    existing_ans = CandidateAnswer.query.filter_by(question_id=question.id).first()
    if existing_ans:
        ans = existing_ans
        ans.answer_text = answer_text
        ans.correctness_score = eval_result["correctness_score"]
        ans.relevance_score = eval_result["relevance_score"]
        ans.completeness_score = eval_result["completeness_score"]
        ans.clarity_score = eval_result["clarity_score"]
        ans.final_score = eval_result["final_score"]
        ans.feedback = eval_result["feedback"]
        ans.positive_points = json.dumps(eval_result["positive_points"])
        ans.missing_concepts = json.dumps(eval_result["missing_concepts"])
        ans.mistakes = json.dumps(eval_result["mistakes"])
        ans.improvement_suggestions = json.dumps(eval_result["improvement_suggestions"])
        ans.evaluation_source = eval_result["evaluation_source"]
        ans.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        ans = CandidateAnswer(
            session_id=sess.id,
            question_id=question.id,
            answer_text=answer_text,
            correctness_score=eval_result["correctness_score"],
            relevance_score=eval_result["relevance_score"],
            completeness_score=eval_result["completeness_score"],
            clarity_score=eval_result["clarity_score"],
            final_score=eval_result["final_score"],
            feedback=eval_result["feedback"],
            positive_points=json.dumps(eval_result["positive_points"]),
            missing_concepts=json.dumps(eval_result["missing_concepts"]),
            mistakes=json.dumps(eval_result["mistakes"]),
            improvement_suggestions=json.dumps(eval_result["improvement_suggestions"]),
            evaluation_source=eval_result["evaluation_source"],
        )
        db.session.add(ans)

    db.session.commit()
    refresh_user_performance_and_recommendations(user.id)

    return jsonify(
        {
            "message": "Answer evaluated successfully.",
            "evaluation": ans.to_dict(include_reference=True),
            "answered_count": CandidateAnswer.query.filter_by(session_id=sess.id).count(),
            "total_questions": sess.total_questions,
        }
    ), 200


@interview_bp.route("/api/interview/complete", methods=["POST"])
@api_login_required
def api_complete_interview(user):
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")

    if not session_id:
        return jsonify({"error": "session_id is required."}), 400

    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    answers = CandidateAnswer.query.filter_by(session_id=sess.id).all()
    if not answers:
        return jsonify({"error": "Please answer at least one question before completing the interview."}), 400

    overall_score = round(sum(a.final_score for a in answers) / len(answers), 2)
    overall_pct = round(overall_score * 10.0, 1)

    sess.overall_score = overall_score
    sess.overall_percentage = overall_pct
    sess.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    sess.status = "completed"
    db.session.commit()

    perf_summary = refresh_user_performance_and_recommendations(user.id)
    report_data = build_and_save_report(sess, force_rebuild=True)

    return jsonify(
        {
            "message": "Interview completed and report generated.",
            "session": sess.to_dict(),
            "report": report_data,
            "performance": perf_summary,
        }
    ), 200
