"""Dashboard, performance analytics, history, and recommendation routes."""

from flask import Blueprint, jsonify, redirect, render_template, url_for

from models.interview import CandidateAnswer, InterviewSession
from models.performance import Recommendation, TopicPerformance
from routes.auth import api_login_required, get_current_user, login_required
from services.ai_service import get_ai_status
from services.recommendation import _recommend_next_difficulty, refresh_user_performance_and_recommendations

dashboard_bp = Blueprint("dashboard", __name__)


def _build_user_dashboard_data(user_id: int) -> dict:
    """Compute all dashboard & analytics metrics directly from stored database records."""
    completed_sessions = (
        InterviewSession.query.filter_by(user_id=user_id, status="completed")
        .order_by(InterviewSession.completed_at.asc(), InterviewSession.id.asc())
        .all()
    )
    all_sessions = (
        InterviewSession.query.filter_by(user_id=user_id)
        .order_by(InterviewSession.started_at.desc(), InterviewSession.id.desc())
        .all()
    )

    scores = [float(s.overall_score) for s in completed_sessions if s.overall_score is not None]
    total_interviews = len(completed_sessions)
    avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
    highest_score = round(max(scores), 2) if scores else 0.0
    latest_score = round(scores[-1], 2) if scores else 0.0

    # Improvement percentage comparing first completed session vs latest completed session
    improvement_pct = 0.0
    if len(scores) >= 2 and scores[0] > 0:
        improvement_pct = round(((scores[-1] - scores[0]) / scores[0]) * 100.0, 1)

    topic_perfs = (
        TopicPerformance.query.filter_by(user_id=user_id)
        .order_by(TopicPerformance.average_percentage.desc())
        .all()
    )
    strongest_topic = topic_perfs[0].to_dict() if topic_perfs else None
    weakest_topic = topic_perfs[-1].to_dict() if topic_perfs else None
    weak_topics = [t.to_dict() for t in topic_perfs if t.performance_status == "Weak"]

    recs = (
        Recommendation.query.filter_by(user_id=user_id)
        .order_by(Recommendation.priority.asc())
        .all()
    )

    score_trends = [
        {
            "session_id": s.id,
            "label": f"#{s.id} {s.job_role[:18]}",
            "date": (s.completed_at or s.started_at).strftime("%b %d"),
            "score": round(s.overall_score or 0.0, 2),
            "percentage": round(s.overall_percentage or 0.0, 1),
            "difficulty": s.difficulty,
        }
        for s in completed_sessions
    ]

    # Rubric component averages across all user answers
    answers = (
        CandidateAnswer.query.join(InterviewSession, CandidateAnswer.session_id == InterviewSession.id)
        .filter(InterviewSession.user_id == user_id)
        .all()
    )
    rubric_averages = {
        "correctness": round(sum(a.correctness_score for a in answers) / len(answers), 2) if answers else 0.0,
        "relevance": round(sum(a.relevance_score for a in answers) / len(answers), 2) if answers else 0.0,
        "completeness": round(sum(a.completeness_score for a in answers) / len(answers), 2) if answers else 0.0,
        "clarity": round(sum(a.clarity_score for a in answers) / len(answers), 2) if answers else 0.0,
        "total_answers": len(answers),
    }

    return {
        "summary": {
            "total_interviews": total_interviews,
            "total_sessions_started": len(all_sessions),
            "average_score": avg_score,
            "average_percentage": round(avg_score * 10.0, 1),
            "highest_score": highest_score,
            "latest_score": latest_score,
            "improvement_percentage": improvement_pct,
            "strongest_topic": strongest_topic,
            "weakest_topic": weakest_topic,
            "recommended_next_difficulty": _recommend_next_difficulty(avg_score) if total_interviews else "Medium",
        },
        "topic_performance": [t.to_dict() for t in topic_perfs],
        "weak_topics": weak_topics,
        "recommendations": [r.to_dict() for r in recs],
        "recent_interviews": [s.to_dict() for s in all_sessions[:6]],
        "score_trends": score_trends,
        "rubric_averages": rubric_averages,
    }


# --- Page Routes ---

@dashboard_bp.route("/")
def index_page():
    user = get_current_user()
    return render_template("index.html", user=user, ai_status=get_ai_status())


@dashboard_bp.route("/dashboard")
@login_required
def dashboard_page():
    user = get_current_user()
    return render_template("dashboard.html", user=user)


@dashboard_bp.route("/results/<int:session_id>")
@login_required
def results_page(session_id: int):
    user = get_current_user()
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return redirect(url_for("dashboard.dashboard_page"))
    return render_template("results.html", user=user, interview_session=sess)


@dashboard_bp.route("/analytics")
@login_required
def analytics_page():
    user = get_current_user()
    return render_template("analytics.html", user=user)


@dashboard_bp.route("/history")
@login_required
def history_page():
    user = get_current_user()
    return render_template("history.html", user=user)


# --- REST API Endpoints ---

@dashboard_bp.route("/api/dashboard", methods=["GET"])
@api_login_required
def api_dashboard(user):
    return jsonify(_build_user_dashboard_data(user.id)), 200


@dashboard_bp.route("/api/performance", methods=["GET"])
@api_login_required
def api_performance(user):
    return jsonify(_build_user_dashboard_data(user.id)), 200


@dashboard_bp.route("/api/history", methods=["GET"])
@api_login_required
def api_history(user):
    sessions = (
        InterviewSession.query.filter_by(user_id=user.id)
        .order_by(InterviewSession.started_at.desc(), InterviewSession.id.desc())
        .all()
    )
    return jsonify({"history": [s.to_dict() for s in sessions]}), 200


@dashboard_bp.route("/api/history/<int:session_id>", methods=["GET"])
@api_login_required
def api_history_detail(user, session_id: int):
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview record not found."}), 404

    payload = sess.to_dict()
    payload["questions"] = [q.to_dict(include_expected=True) for q in sess.questions]
    return jsonify({"session": payload}), 200


@dashboard_bp.route("/api/recommendations", methods=["GET"])
@api_login_required
def api_recommendations(user):
    recs = (
        Recommendation.query.filter_by(user_id=user.id)
        .order_by(Recommendation.priority.asc())
        .all()
    )
    if not recs:
        perf = refresh_user_performance_and_recommendations(user.id)
        return jsonify({"recommendations": perf["recommendations"], "weak_topics": perf["weak_topics"]}), 200

    weak_topics = [
        t.to_dict()
        for t in TopicPerformance.query.filter_by(user_id=user.id, performance_status="Weak").all()
    ]
    return jsonify(
        {
            "recommendations": [r.to_dict() for r in recs],
            "weak_topics": weak_topics,
        }
    ), 200
