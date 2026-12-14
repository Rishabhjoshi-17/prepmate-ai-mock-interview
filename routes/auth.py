"""Authentication and user profile routes."""

from functools import wraps
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from models import db
from models.user import User

auth_bp = Blueprint("auth", __name__)


def get_current_user():
    """Return the logged-in User object or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(view_func):
    """Redirect unauthenticated HTML requests to the login page."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not get_current_user():
            return redirect(url_for("auth.login_page", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def api_login_required(view_func):
    """Return 401 JSON for unauthenticated API requests."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return view_func(user, *args, **kwargs)

    return wrapped


# --- Page Routes ---

@auth_bp.route("/login")
def login_page():
    if get_current_user():
        return redirect(url_for("dashboard.dashboard_page"))
    return render_template("login.html")


@auth_bp.route("/register")
def register_page():
    if get_current_user():
        return redirect(url_for("dashboard.dashboard_page"))
    return render_template("register.html")


@auth_bp.route("/profile")
@login_required
def profile_page():
    return render_template("profile.html", user=get_current_user())


# --- REST API Endpoints ---

@auth_bp.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""
    preferred_theme = (data.get("preferred_theme") or "dark").strip().lower()

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400
    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "Please provide a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long."}), 400
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match."}), 400
    if preferred_theme not in ("light", "dark"):
        preferred_theme = "dark"

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists."}), 409

    user = User(
        full_name=full_name,
        email=email,
        preferred_theme=preferred_theme,
        target_role=(data.get("target_role") or "").strip(),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    session["user_id"] = user.id
    return jsonify({"message": "Registration successful.", "user": user.to_dict()}), 201


@auth_bp.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid email or password."}), 401

    session["user_id"] = user.id
    return jsonify({"message": "Login successful.", "user": user.to_dict()}), 200


@auth_bp.route("/api/logout", methods=["POST"])
def api_logout():
    session.pop("user_id", None)
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.route("/api/profile", methods=["GET"])
@api_login_required
def api_get_profile(user):
    return jsonify({"user": user.to_dict()}), 200


@auth_bp.route("/api/profile", methods=["PUT"])
@api_login_required
def api_update_profile(user):
    data = request.get_json(silent=True) or {}

    if "full_name" in data:
        name = (data.get("full_name") or "").strip()
        if len(name) < 2:
            return jsonify({"error": "Full name must be at least 2 characters."}), 400
        user.full_name = name

    if "target_role" in data:
        user.target_role = (data.get("target_role") or "").strip()[:120]

    if "preferred_theme" in data:
        theme = (data.get("preferred_theme") or "").strip().lower()
        if theme in ("light", "dark"):
            user.preferred_theme = theme

    new_password = data.get("new_password") or ""
    if new_password:
        current_password = data.get("current_password") or ""
        if not user.check_password(current_password):
            return jsonify({"error": "Current password is incorrect."}), 400
        if len(new_password) < 6:
            return jsonify({"error": "New password must be at least 6 characters."}), 400
        user.set_password(new_password)

    db.session.commit()
    return jsonify({"message": "Profile updated successfully.", "user": user.to_dict()}), 200
