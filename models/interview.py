"""Interview session, topic, question, and candidate answer models."""

import json
from datetime import datetime, timezone
from models import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class InterviewSession(db.Model):
    """Represents a single mock interview attempt by a user."""

    __tablename__ = "interview_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    job_role = db.Column(db.String(150), nullable=False)
    difficulty = db.Column(db.String(40), nullable=False)
    interview_type = db.Column(db.String(60), nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=True, default=20)
    focus_weak_topics = db.Column(db.Boolean, nullable=False, default=False)
    overall_score = db.Column(db.Float, nullable=True)
    overall_percentage = db.Column(db.Float, nullable=True)
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(30), nullable=False, default="in_progress")
    ai_mode_used = db.Column(db.String(30), nullable=False, default="demo_local")

    topics = db.relationship(
        "InterviewTopic",
        backref="session",
        lazy=True,
        cascade="all, delete-orphan",
    )
    questions = db.relationship(
        "InterviewQuestion",
        backref="session",
        lazy=True,
        order_by="InterviewQuestion.question_order",
        cascade="all, delete-orphan",
    )
    answers = db.relationship(
        "CandidateAnswer",
        backref="session",
        lazy=True,
        cascade="all, delete-orphan",
    )
    report = db.relationship(
        "PerformanceReport",
        backref="session",
        uselist=False,
        lazy=True,
        cascade="all, delete-orphan",
    )

    def to_dict(self, include_questions: bool = False) -> dict:
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "job_role": self.job_role,
            "difficulty": self.difficulty,
            "interview_type": self.interview_type,
            "total_questions": self.total_questions,
            "duration_minutes": self.duration_minutes,
            "focus_weak_topics": self.focus_weak_topics,
            "overall_score": round(self.overall_score, 2) if self.overall_score is not None else None,
            "overall_percentage": round(self.overall_percentage, 1) if self.overall_percentage is not None else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "status": self.status,
            "ai_mode_used": self.ai_mode_used,
            "topics": [t.topic_name for t in self.topics],
            "answered_count": len(self.answers),
        }
        if include_questions:
            data["questions"] = [q.to_dict() for q in self.questions]
        return data


class InterviewTopic(db.Model):
    """Topics chosen for a specific interview session."""

    __tablename__ = "interview_topics"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("interview_sessions.id"), nullable=False, index=True)
    topic_name = db.Column(db.String(120), nullable=False)
    is_custom = db.Column(db.Boolean, nullable=False, default=False)


class InterviewQuestion(db.Model):
    """Generated interview question and its reference evaluation metadata."""

    __tablename__ = "interview_questions"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("interview_sessions.id"), nullable=False, index=True)
    question_order = db.Column(db.Integer, nullable=False, default=1)
    question_text = db.Column(db.Text, nullable=False)
    expected_answer = db.Column(db.Text, nullable=False)
    key_concepts = db.Column(db.Text, nullable=False, default="[]")
    topic = db.Column(db.String(120), nullable=False)
    difficulty = db.Column(db.String(40), nullable=False)
    question_source = db.Column(db.String(40), nullable=False, default="local_bank")

    answer = db.relationship(
        "CandidateAnswer",
        backref="question",
        uselist=False,
        lazy=True,
        cascade="all, delete-orphan",
    )

    def get_key_concepts(self) -> list:
        try:
            return json.loads(self.key_concepts or "[]")
        except (TypeError, ValueError):
            return []

    def to_dict(self, include_expected: bool = False) -> dict:
        data = {
            "id": self.id,
            "session_id": self.session_id,
            "question_order": self.question_order,
            "question_text": self.question_text,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "question_source": self.question_source,
            "answered": self.answer is not None,
            "answer": self.answer.to_dict() if self.answer else None,
        }
        if include_expected:
            data["expected_answer"] = self.expected_answer
            data["key_concepts"] = self.get_key_concepts()
        return data


class CandidateAnswer(db.Model):
    """Submitted candidate response and its rubric-based evaluation."""

    __tablename__ = "candidate_answers"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("interview_sessions.id"), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("interview_questions.id"), nullable=False, unique=True)
    answer_text = db.Column(db.Text, nullable=False)
    correctness_score = db.Column(db.Float, nullable=False)
    relevance_score = db.Column(db.Float, nullable=False)
    completeness_score = db.Column(db.Float, nullable=False)
    clarity_score = db.Column(db.Float, nullable=False)
    final_score = db.Column(db.Float, nullable=False)
    feedback = db.Column(db.Text, nullable=False)
    positive_points = db.Column(db.Text, nullable=False, default="[]")
    missing_concepts = db.Column(db.Text, nullable=False, default="[]")
    mistakes = db.Column(db.Text, nullable=False, default="[]")
    improvement_suggestions = db.Column(db.Text, nullable=False, default="[]")
    evaluation_source = db.Column(db.String(40), nullable=False, default="local_nlp")
    submitted_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    @staticmethod
    def _parse_json_list(raw: str) -> list:
        try:
            parsed = json.loads(raw or "[]")
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self, include_reference: bool = True) -> dict:
        data = {
            "id": self.id,
            "session_id": self.session_id,
            "question_id": self.question_id,
            "answer_text": self.answer_text,
            "correctness_score": round(self.correctness_score, 2),
            "relevance_score": round(self.relevance_score, 2),
            "completeness_score": round(self.completeness_score, 2),
            "clarity_score": round(self.clarity_score, 2),
            "final_score": round(self.final_score, 2),
            "feedback": self.feedback,
            "positive_points": self._parse_json_list(self.positive_points),
            "missing_concepts": self._parse_json_list(self.missing_concepts),
            "mistakes": self._parse_json_list(self.mistakes),
            "improvement_suggestions": self._parse_json_list(self.improvement_suggestions),
            "evaluation_source": self.evaluation_source,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
        }
        if include_reference and self.question:
            data["reference_answer"] = self.question.expected_answer
        return data
