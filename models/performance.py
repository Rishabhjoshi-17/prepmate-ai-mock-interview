"""Aggregated topic performance, personalized recommendations, and stored reports."""

import json
from datetime import datetime, timezone
from models import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TopicPerformance(db.Model):
    """Tracks historical topic performance per user across all sessions."""

    __tablename__ = "topic_performance"
    __table_args__ = (
        db.UniqueConstraint("user_id", "topic", name="uq_user_topic_perf"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    topic = db.Column(db.String(120), nullable=False)
    average_score = db.Column(db.Float, nullable=False, default=0.0)
    average_percentage = db.Column(db.Float, nullable=False, default=0.0)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    performance_status = db.Column(db.String(40), nullable=False, default="Insufficient Data")
    last_updated = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "topic": self.topic,
            "average_score": round(self.average_score, 2),
            "average_percentage": round(self.average_percentage, 1),
            "attempts": self.attempts,
            "performance_status": self.performance_status,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
        }


class Recommendation(db.Model):
    """Actionable preparation recommendations generated for a user."""

    __tablename__ = "recommendations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    topic = db.Column(db.String(120), nullable=False)
    recommendation_text = db.Column(db.Text, nullable=False)
    recommended_actions = db.Column(db.Text, nullable=False, default="[]")
    recommended_difficulty = db.Column(db.String(40), nullable=False, default="Medium")
    priority = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        try:
            actions = json.loads(self.recommended_actions or "[]")
        except (TypeError, ValueError):
            actions = []
        return {
            "id": self.id,
            "user_id": self.user_id,
            "topic": self.topic,
            "recommendation_text": self.recommendation_text,
            "recommended_actions": actions,
            "recommended_difficulty": self.recommended_difficulty,
            "priority": self.priority,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class PerformanceReport(db.Model):
    """Persisted structured performance report for a completed interview session."""

    __tablename__ = "performance_reports"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("interview_sessions.id"), nullable=False, unique=True)
    report_data = db.Column(db.Text, nullable=False)
    generated_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def get_data(self) -> dict:
        try:
            return json.loads(self.report_data or "{}")
        except (TypeError, ValueError):
            return {}

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "report_data": self.get_data(),
            "generated_at": self.generated_at.isoformat() if self.generated_at else None,
        }
