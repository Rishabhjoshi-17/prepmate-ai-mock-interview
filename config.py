"""Application configuration for PrepMate."""

import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)

load_dotenv(os.path.join(BASE_DIR, ".env"))


def _build_database_uri() -> str:
    """Return configured SQLAlchemy URI, defaulting to local SQLite."""
    env_uri = os.getenv("DATABASE_URL", "").strip()
    if env_uri:
        return env_uri
    sqlite_path = os.path.join(INSTANCE_DIR, "prepmate.db").replace("\\", "/")
    return f"sqlite:///{sqlite_path}"


class Config:
    """Base Flask configuration supporting SQLite and future MySQL migration."""

    SECRET_KEY = os.getenv("SECRET_KEY", "prepmate-fallback-secret-key")
    SQLALCHEMY_DATABASE_URI = _build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # AI Service Settings
    AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").strip().lower()
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
    AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "20"))

    # Synopsis Evaluation Rubric Weights (must sum to 1.0)
    RUBRIC_WEIGHTS = {
        "correctness": 0.40,
        "relevance": 0.25,
        "completeness": 0.20,
        "clarity": 0.15,
    }

    # Weak topic threshold (< 60% / < 6.0 out of 10)
    WEAK_TOPIC_THRESHOLD_PERCENT = 60.0
    STRONG_TOPIC_THRESHOLD_PERCENT = 75.0
    MIN_ATTEMPTS_FOR_RELIABLE_WEAKNESS = 1


class TestConfig(Config):
    """Testing configuration using an isolated in-memory or temporary SQLite database."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    AI_PROVIDER = "demo"
    OPENAI_API_KEY = ""
    GEMINI_API_KEY = ""
