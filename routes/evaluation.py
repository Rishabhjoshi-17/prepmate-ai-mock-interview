"""Evaluation and AI status REST endpoints."""

from flask import Blueprint, jsonify, request
from models.interview import CandidateAnswer, InterviewSession
from routes.auth import api_login_required
from services.ai_service import get_ai_status
from services.answer_evaluator import evaluate_candidate_answer

evaluation_bp = Blueprint("evaluation", __name__)


@evaluation_bp.route("/api/system/ai-status", methods=["GET"])
def api_ai_status():
    """Return whether Live AI Mode or Local Demo Mode is active."""
    return jsonify(get_ai_status()), 200


@evaluation_bp.route("/api/evaluate-answer", methods=["POST"])
@api_login_required
def api_evaluate_answer(user):
    """Evaluate a candidate response against expected answer & concepts using the rubric."""
    data = request.get_json(silent=True) or {}
    question_text = (data.get("question_text") or "").strip()
    expected_answer = (data.get("expected_answer") or "").strip()
    candidate_answer = (data.get("answer_text") or "").strip()
    topic = (data.get("topic") or "General").strip()
    job_role = (data.get("job_role") or "Candidate").strip()
    key_concepts = data.get("key_concepts") or []

    if not question_text or not candidate_answer:
        return jsonify({"error": "question_text and answer_text are required."}), 400

    result = evaluate_candidate_answer(
        question_text=question_text,
        expected_answer=expected_answer or question_text,
        key_concepts=key_concepts,
        candidate_answer=candidate_answer,
        topic=topic,
        job_role=job_role,
    )
    return jsonify({"evaluation": result}), 200


@evaluation_bp.route("/api/evaluation/<int:answer_id>", methods=["GET"])
@api_login_required
def api_get_evaluation(user, answer_id: int):
    ans = (
        CandidateAnswer.query.join(InterviewSession, CandidateAnswer.session_id == InterviewSession.id)
        .filter(CandidateAnswer.id == answer_id, InterviewSession.user_id == user.id)
        .first()
    )
    if not ans:
        return jsonify({"error": "Evaluation record not found."}), 404
    return jsonify({"evaluation": ans.to_dict(include_reference=True)}), 200
