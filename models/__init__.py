"""SQLAlchemy database instance and model exports."""

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

from models.user import User  # noqa: E402, F401
from models.interview import (  # noqa: E402, F401
    InterviewSession,
    InterviewTopic,
    InterviewQuestion,
    CandidateAnswer,
)
from models.performance import (  # noqa: E402, F401
    TopicPerformance,
    Recommendation,
    PerformanceReport,
)
