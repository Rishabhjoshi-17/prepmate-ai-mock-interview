"""Main Flask application factory and entry point for PrepMate."""

from flask import Flask, jsonify
from config import Config
from models import db
from routes.auth import auth_bp, get_current_user
from routes.dashboard import dashboard_bp
from routes.evaluation import evaluation_bp
from routes.interview import interview_bp
from routes.reports import reports_bp
from services.ai_service import get_ai_status


def create_app(config_class=Config) -> Flask:
    """Create and configure the PrepMate Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(interview_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(reports_bp)

    @app.context_processor
    def inject_global_context():
        return {
            "current_user": get_current_user(),
            "ai_status": get_ai_status(),
        }

    @app.route("/api/health")
    def health_check():
        return jsonify({"status": "ok", "app": "PrepMate", "ai": get_ai_status()}), 200

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
