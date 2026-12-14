"""Detailed Performance Report view and PDF download routes."""

from io import BytesIO
from flask import Blueprint, jsonify, redirect, render_template, send_file, url_for

from models.interview import InterviewSession
from routes.auth import api_login_required, get_current_user, login_required
from services.report_generator import build_and_save_report, generate_report_pdf_bytes

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/report/<int:session_id>")
@login_required
def report_page(session_id: int):
    user = get_current_user()
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return redirect(url_for("dashboard.history_page"))

    report_data = build_and_save_report(sess, force_rebuild=False)
    return render_template("report.html", user=user, interview_session=sess, report=report_data)


@reports_bp.route("/api/report/<int:session_id>", methods=["GET"])
@api_login_required
def api_get_report(user, session_id: int):
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    report_data = build_and_save_report(sess, force_rebuild=False)
    return jsonify({"report": report_data}), 200


@reports_bp.route("/api/report/<int:session_id>/pdf", methods=["GET"])
@api_login_required
def api_download_report_pdf(user, session_id: int):
    sess = InterviewSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not sess:
        return jsonify({"error": "Interview session not found."}), 404

    report_data = build_and_save_report(sess, force_rebuild=False)
    pdf_bytes = generate_report_pdf_bytes(report_data)
    filename = f"PrepMate_Report_Session_{sess.id}.pdf"

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
