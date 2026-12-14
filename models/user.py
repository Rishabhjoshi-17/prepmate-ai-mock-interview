"""User model for authentication and profile preferences."""

from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from models import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    """Registered PrepMate candidate account."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    preferred_theme = db.Column(db.String(20), nullable=False, default="dark")
    target_role = db.Column(db.String(120), nullable=True, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    sessions = db.relationship(
        "InterviewSession",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
    )
    topic_performances = db.relationship(
        "TopicPerformance",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
    )
    recommendations = db.relationship(
        "Recommendation",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "preferred_theme": self.preferred_theme,
            "target_role": self.target_role or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
