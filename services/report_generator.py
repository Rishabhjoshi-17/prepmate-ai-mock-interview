"""Detailed 9-section Performance Report builder and styled PDF generator."""

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from io import BytesIO
from fpdf import FPDF

from models import db
from models.interview import InterviewSession
from models.performance import PerformanceReport
from services.ai_service import call_llm_json
from services.recommendation import _build_topic_actions, _recommend_next_difficulty
from services.scoring import classify_performance, classify_topic_status


def _pdf_safe(text) -> str:
    """Normalize text to Latin-1 safe characters for standard PDF fonts."""
    if text is None:
        return ""
    s = str(text)
    replacements = {
        "\u2014": " - ",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2192": "->",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "replace").decode("latin-1")


def build_and_save_report(session: InterviewSession, force_rebuild: bool = False) -> dict:
    """
    Build all 9 mandatory report sections from actual stored session records
    and persist to performance_reports.
    """
    if session.report and not force_rebuild:
        existing = session.report.get_data()
        if existing:
            return existing

    user = session.user
    questions = sorted(session.questions, key=lambda q: q.question_order)
    answered_pairs = [(q, q.answer) for q in questions if q.answer is not None]

    # 1. Candidate Information
    interview_dt = session.completed_at or session.started_at or datetime.now(timezone.utc).replace(tzinfo=None)
    candidate_info = {
        "candidate_name": user.full_name if user else "Candidate",
        "candidate_email": user.email if user else "",
        "job_role": session.job_role,
        "selected_topics": [t.topic_name for t in session.topics],
        "interview_date": interview_dt.strftime("%Y-%m-%d %H:%M UTC"),
        "difficulty": session.difficulty,
        "interview_type": session.interview_type,
        "total_questions_configured": session.total_questions,
        "total_questions_attempted": len(answered_pairs),
        "ai_mode_used": "Live AI Mode" if session.ai_mode_used == "live_ai" else "Local Demo Mode",
    }

    # 2. Overall Performance Summary
    all_scores = [a.final_score for _, a in answered_pairs]
    overall_score = round(sum(all_scores) / len(all_scores), 2) if all_scores else 0.0
    overall_pct = round(overall_score * 10.0, 1)
    classification = classify_performance(overall_score)
    strong_q_count = sum(1 for s in all_scores if s >= 7.0)
    improve_q_count = sum(1 for s in all_scores if s < 6.0)

    overall_summary = {
        "overall_score": overall_score,
        "overall_percentage": overall_pct,
        "performance_classification": classification,
        "strong_answers_count": strong_q_count,
        "needs_improvement_count": improve_q_count,
        "completion_status": session.status.replace("_", " ").title(),
    }

    # 3. Question-wise Evaluation & Topic aggregation
    question_wise = []
    topic_scores = defaultdict(list)
    topic_missing = defaultdict(Counter)
    topic_mistakes = defaultdict(list)
    topic_positives = defaultdict(list)

    for q, a in answered_pairs:
        missing = a._parse_json_list(a.missing_concepts)
        mistakes = a._parse_json_list(a.mistakes)
        positives = a._parse_json_list(a.positive_points)
        suggestions = a._parse_json_list(a.improvement_suggestions)

        topic_scores[q.topic].append(a.final_score)
        for mc in missing:
            topic_missing[q.topic][mc] += 1
        topic_mistakes[q.topic].extend(mistakes)
        topic_positives[q.topic].extend(positives)

        question_wise.append(
            {
                "question_order": q.question_order,
                "topic": q.topic,
                "difficulty": q.difficulty,
                "question_source": q.question_source,
                "question_text": q.question_text,
                "candidate_answer": a.answer_text,
                "correctness_score": round(a.correctness_score, 2),
                "relevance_score": round(a.relevance_score, 2),
                "completeness_score": round(a.completeness_score, 2),
                "clarity_score": round(a.clarity_score, 2),
                "final_score": round(a.final_score, 2),
                "ai_feedback": a.feedback,
                "positive_points": positives,
                "missing_concepts": missing,
                "mistakes": mistakes,
                "reference_answer": q.expected_answer,
                "improvement_suggestions": suggestions,
                "evaluation_source": a.evaluation_source,
            }
        )

    # 4. Topic-wise Performance
    topic_breakdown = []
    strong_topics = []
    weak_topics_detail = []

    for topic_name, scores in topic_scores.items():
        avg = round(sum(scores) / len(scores), 2)
        pct = round(avg * 10.0, 1)
        status = classify_topic_status(pct, len(scores))
        topic_entry = {
            "topic": topic_name,
            "average_score": avg,
            "percentage": pct,
            "questions_count": len(scores),
            "status": status,
        }
        topic_breakdown.append(topic_entry)

        top_missing = [m for m, _ in topic_missing[topic_name].most_common(5)]
        if pct < 60.0:
            why_msg = (
                f"Average score in {topic_name} is {pct}% (below the 60% mastery benchmark)."
                + (f" Key concepts omitted: {', '.join(top_missing[:3])}." if top_missing else "")
            )
            weak_topics_detail.append(
                {
                    "topic": topic_name,
                    "average_score": avg,
                    "percentage": pct,
                    "questions_count": len(scores),
                    "concepts_not_understood": top_missing,
                    "mistakes_made": topic_mistakes[topic_name][:4],
                    "why_needs_improvement": why_msg,
                }
            )
        elif pct >= 75.0:
            strong_topics.append(
                {
                    "topic": topic_name,
                    "average_score": avg,
                    "percentage": pct,
                    "questions_count": len(scores),
                    "strengths": topic_positives[topic_name][:3] or [f"Strong grasp of {topic_name} fundamentals."],
                }
            )

    topic_breakdown.sort(key=lambda t: t["percentage"], reverse=True)
    weak_topics_detail.sort(key=lambda t: t["percentage"])

    # 5. Personalized Recommendations
    personalized_recommendations = []
    if weak_topics_detail:
        for wt in weak_topics_detail:
            next_diff = _recommend_next_difficulty(wt["average_score"])
            actions = _build_topic_actions(
                wt["topic"],
                wt["concepts_not_understood"],
                wt["percentage"],
                next_diff,
            )
            personalized_recommendations.append(
                {
                    "topic": wt["topic"],
                    "concepts_to_revise": wt["concepts_not_understood"] or [f"{wt['topic']} Core Concepts"],
                    "suggested_practice_areas": actions,
                    "suggested_next_topic": wt["topic"],
                    "recommended_difficulty": next_diff,
                    "focus_note": f"Prioritize targeted revision on {wt['topic']} before advancing to harder levels.",
                }
            )
    elif topic_breakdown:
        lowest = min(topic_breakdown, key=lambda x: x["percentage"])
        next_diff = _recommend_next_difficulty(overall_score)
        personalized_recommendations.append(
            {
                "topic": lowest["topic"],
                "concepts_to_revise": [f"Advanced edge cases in {lowest['topic']}"],
                "suggested_practice_areas": [
                    f"Practice {next_diff}-level scenarios in {lowest['topic']}.",
                    "Incorporate architectural trade-offs and concrete examples into responses.",
                ],
                "suggested_next_topic": lowest["topic"],
                "recommended_difficulty": next_diff,
                "focus_note": "No weak topics below 60% in this session. Step up difficulty for continuous growth.",
            }
        )

    # 6. Strength Analysis
    strongest_concepts = []
    for st in strong_topics:
        strongest_concepts.extend(st.get("strengths", []))
    if not strongest_concepts and topic_positives:
        for pts in topic_positives.values():
            strongest_concepts.extend(pts[:2])

    strength_analysis = {
        "strong_topics": strong_topics,
        "key_strengths": strongest_concepts[:6] or ["Completed structured interview questions and demonstrated willingness to engage with the topic."],
    }

    # 7. Overall Improvement Plan
    improvement_plan = []
    ordered_for_plan = sorted(topic_breakdown, key=lambda x: x["percentage"])
    for idx, item in enumerate(ordered_for_plan[:5], start=1):
        if item["percentage"] < 60.0:
            action = f"Immediate focus: revise fundamentals and missed concepts ({item['percentage']}%)."
        elif item["percentage"] < 75.0:
            action = f"Consolidate intermediate concepts and practice structured examples ({item['percentage']}%)."
        else:
            action = f"Maintain mastery and challenge yourself with harder scenarios ({item['percentage']}%)."
        improvement_plan.append(
            {
                "priority": f"Priority {idx}",
                "topic": item["topic"],
                "current_percentage": item["percentage"],
                "action": action,
            }
        )

    # 8. Final Summary
    final_summary = _generate_final_summary(
        job_role=session.job_role,
        overall_score=overall_score,
        overall_pct=overall_pct,
        classification=classification,
        strong_topics=[s["topic"] for s in strong_topics],
        weak_topics=[w["topic"] for w in weak_topics_detail],
        recommended_diff=_recommend_next_difficulty(overall_score),
    )

    report_payload = {
        "session_id": session.id,
        "generated_at": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M UTC"),
        "candidate_info": candidate_info,
        "overall_summary": overall_summary,
        "question_wise": question_wise,
        "topic_performance": {
            "topics": topic_breakdown,
            "strong_topics": [s["topic"] for s in strong_topics],
            "weak_topics": [w["topic"] for w in weak_topics_detail],
        },
        "weak_topic_identification": weak_topics_detail,
        "personalized_recommendations": personalized_recommendations,
        "strength_analysis": strength_analysis,
        "improvement_plan": improvement_plan,
        "final_summary": final_summary,
    }

    if session.report:
        session.report.report_data = json.dumps(report_payload)
        session.report.generated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        db.session.add(
            PerformanceReport(
                session_id=session.id,
                report_data=json.dumps(report_payload),
            )
        )
    db.session.commit()
    return report_payload


def _generate_final_summary(
    job_role: str,
    overall_score: float,
    overall_pct: float,
    classification: str,
    strong_topics: list,
    weak_topics: list,
    recommended_diff: str,
) -> dict:
    """Create the executive performance summary narrative (AI-assisted or local)."""
    ai_res = call_llm_json(
        "Summarize a candidate's mock interview performance in JSON: "
        '{"overview": "...", "strongest_skills": "...", "weakest_skills": "...", "next_steps": "..."}',
        f"Role: {job_role}, Overall: {overall_score}/10 ({overall_pct}% - {classification}), "
        f"Strong Topics: {strong_topics}, Weak Topics: {weak_topics}, Recommended Difficulty: {recommended_diff}",
    )
    if isinstance(ai_res, dict) and ai_res.get("overview"):
        return {
            "overview": str(ai_res.get("overview", "")),
            "strongest_skills": str(ai_res.get("strongest_skills", ", ".join(strong_topics) or "Developing baseline")),
            "weakest_skills": str(ai_res.get("weakest_skills", ", ".join(weak_topics) or "None below threshold")),
            "next_steps": str(ai_res.get("next_steps", f"Attempt a {recommended_diff} interview next.")),
        }

    strong_str = ", ".join(strong_topics) if strong_topics else "Consistent baseline engagement across topics"
    weak_str = ", ".join(weak_topics) if weak_topics else "No topic fell below the 60% weakness threshold"

    overview = (
        f"For the {job_role} mock interview, the candidate achieved an overall score of "
        f"{overall_score}/10 ({overall_pct}%), classified as '{classification}'."
    )
    if weak_topics:
        next_steps = (
            f"Focus immediate revision on {', '.join(weak_topics[:3])}, review the reference answers "
            f"for missed concepts, and retake a targeted mock interview at {recommended_diff} difficulty."
        )
    else:
        next_steps = (
            f"Continue building depth across {job_role} topics and advance to {recommended_diff}-level "
            "mock interviews to test complex edge cases."
        )

    return {
        "overview": overview,
        "strongest_skills": strong_str,
        "weakest_skills": weak_str,
        "next_steps": next_steps,
    }


class _PrepMatePDF(FPDF):
    """Custom styled FPDF document with PrepMate header and page footer."""

    def header(self):
        self.set_fill_color(12, 15, 22)
        self.rect(0, 0, 210, 18, "F")
        self.set_fill_color(59, 130, 246)
        self.rect(0, 18, 210, 1.2, "F")
        self.set_xy(12, 4.5)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.cell(95, 8, "PrepMate", border=0, align="L")
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(147, 197, 253)
        self.cell(91, 8, "Intelligent Mock Interview & Performance Evaluation Report", border=0, align="R")
        self.ln(18)

    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(110, 118, 129)
        self.cell(0, 8, f"PrepMate Academic Research Platform  |  Page {self.page_no()}/{{nb}}", align="C")


def generate_report_pdf_bytes(report: dict) -> bytes:
    """Render the complete 9-section performance report as a formatted PDF byte stream."""
    pdf = _PrepMatePDF()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    c_info = report.get("candidate_info", {})
    o_sum = report.get("overall_summary", {})
    q_list = report.get("question_wise", [])
    t_perf = report.get("topic_performance", {}).get("topics", [])
    weak_list = report.get("weak_topic_identification", [])
    recs = report.get("personalized_recommendations", [])
    strengths = report.get("strength_analysis", {})
    plan = report.get("improvement_plan", [])
    f_sum = report.get("final_summary", {})

    def section_heading(title: str):
        if pdf.get_y() > 255:
            pdf.add_page()
        pdf.ln(3)
        pdf.set_fill_color(239, 246, 255)
        pdf.set_draw_color(59, 130, 246)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 8, f"  {_pdf_safe(title)}", border="L", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    # Title banner
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 9, _pdf_safe(f"Interview Performance Report: {c_info.get('job_role', 'Candidate')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(80, 90, 100)
    pdf.cell(0, 5, _pdf_safe(f"Generated on: {report.get('generated_at', '')}   |   Session #{report.get('session_id', '')}   |   Mode: {c_info.get('ai_mode_used', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # 1. Candidate Information
    section_heading("1. Candidate Information")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(30, 41, 59)
    info_rows = [
        ("Candidate Name", c_info.get("candidate_name", "")),
        ("Job Role", c_info.get("job_role", "")),
        ("Selected Topics", ", ".join(c_info.get("selected_topics", []))),
        ("Interview Date", c_info.get("interview_date", "")),
        ("Difficulty & Type", f"{c_info.get('difficulty', '')} | {c_info.get('interview_type', '')}"),
        ("Questions Attempted", f"{c_info.get('total_questions_attempted', 0)} / {c_info.get('total_questions_configured', 0)}"),
    ]
    for label, val in info_rows:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(44, 6, _pdf_safe(label + ":"), border=0)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 6, _pdf_safe(val), new_x="LMARGIN", new_y="NEXT")

    # 2. Overall Performance Summary
    section_heading("2. Overall Performance Summary")
    box_y = pdf.get_y()
    metrics = [
        ("Overall Score", f"{o_sum.get('overall_score', 0)} / 10"),
        ("Percentage", f"{o_sum.get('overall_percentage', 0)}%"),
        ("Classification", o_sum.get("performance_classification", "-")),
        ("Strong / Improve", f"{o_sum.get('strong_answers_count', 0)} / {o_sum.get('needs_improvement_count', 0)}"),
    ]
    col_w = 45
    for idx, (lbl, val) in enumerate(metrics):
        x = 10 + idx * (col_w + 3)
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(x, box_y, col_w, 16, "DF")
        pdf.set_xy(x + 2, box_y + 2.5)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(col_w - 4, 4, _pdf_safe(lbl), align="C")
        pdf.set_xy(x + 2, box_y + 7.5)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(37, 99, 235) if idx in (0, 1) else pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w - 4, 6, _pdf_safe(val), align="C")
    pdf.set_xy(10, box_y + 19)

    # 3. Topic-wise Performance & Chart
    section_heading("3. Topic-wise Performance Analysis")
    if t_perf:
        # Table header
        pdf.set_fill_color(12, 15, 22)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(62, 7, "Topic", border=1, fill=True)
        pdf.cell(28, 7, "Avg Score", border=1, fill=True, align="C")
        pdf.cell(25, 7, "Percent", border=1, fill=True, align="C")
        pdf.cell(35, 7, "Status", border=1, fill=True, align="C")
        pdf.cell(40, 7, "Visual Bar", border=1, fill=True, align="C", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8.5)
        for item in t_perf:
            if pdf.get_y() > 265:
                pdf.add_page()
            pct = float(item.get("percentage", 0))
            status = item.get("status", "")
            pdf.set_text_color(30, 41, 59)
            pdf.cell(62, 7, _pdf_safe(item.get("topic", ""))[:32], border=1)
            pdf.cell(28, 7, f"{item.get('average_score', 0)}/10", border=1, align="C")
            pdf.cell(25, 7, f"{pct}%", border=1, align="C")
            pdf.cell(35, 7, _pdf_safe(status), border=1, align="C")

            # Draw mini progress bar inside cell
            bx = pdf.get_x()
            by = pdf.get_y()
            pdf.cell(40, 7, "", border=1, new_x="LMARGIN", new_y="NEXT")
            pdf.set_fill_color(226, 232, 240)
            pdf.rect(bx + 3, by + 2.2, 34, 2.6, "F")
            if pct < 60:
                pdf.set_fill_color(239, 68, 68)
            elif pct < 75:
                pdf.set_fill_color(245, 158, 11)
            else:
                pdf.set_fill_color(16, 185, 129)
            fill_w = max(1.0, (min(100.0, pct) / 100.0) * 34.0)
            pdf.rect(bx + 3, by + 2.2, fill_w, 2.6, "F")
    else:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, "No topic data recorded.", new_x="LMARGIN", new_y="NEXT")

    # 4. Question-wise Evaluation
    section_heading("4. Question-wise Evaluation (Rubric: 40% / 25% / 20% / 15%)")
    for q in q_list:
        if pdf.get_y() > 235:
            pdf.add_page()
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(
            0,
            6,
            _pdf_safe(f"Q{q['question_order']} [{q['topic']} - {q['difficulty']}]  |  Score: {q['final_score']}/10"),
            border="TLR",
            fill=True,
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.multi_cell(0, 5.2, _pdf_safe(f"Question: {q['question_text']}"), border="LR", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(0, 5, _pdf_safe(f"Your Answer: {q['candidate_answer']}"), border="LR", new_x="LMARGIN", new_y="NEXT")

        rubric_line = (
            f"Rubric -> Correctness: {q['correctness_score']}/10  |  "
            f"Relevance: {q['relevance_score']}/10  |  "
            f"Completeness: {q['completeness_score']}/10  |  "
            f"Clarity: {q['clarity_score']}/10"
        )
        pdf.set_font("Helvetica", "B", 8.2)
        pdf.set_text_color(5, 150, 105)
        pdf.multi_cell(0, 5, _pdf_safe(rubric_line), border="LR", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8.3)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(0, 5, _pdf_safe(f"Feedback: {q['ai_feedback']}"), border="LR", new_x="LMARGIN", new_y="NEXT")
        if q.get("missing_concepts"):
            pdf.set_text_color(185, 28, 28)
            pdf.multi_cell(0, 5, _pdf_safe(f"Missing Concepts: {', '.join(q['missing_concepts'])}"), border="LR", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(0, 5, _pdf_safe(f"Reference Answer: {q['reference_answer']}"), border="LRB", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2.5)

    # 5. Weak Topic Identification
    section_heading("5. Weak Topic Identification")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(30, 41, 59)
    if weak_list:
        for wt in weak_list:
            if pdf.get_y() > 250:
                pdf.add_page()
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(185, 28, 28)
            pdf.cell(0, 6, _pdf_safe(f"* {wt['topic']} ({wt['percentage']}% | Avg {wt['average_score']}/10)"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.8)
            pdf.set_text_color(30, 41, 59)
            pdf.multi_cell(0, 5, _pdf_safe(f"  Reason: {wt.get('why_needs_improvement', '')}"), new_x="LMARGIN", new_y="NEXT")
            if wt.get("concepts_not_understood"):
                pdf.multi_cell(0, 5, _pdf_safe(f"  Missed Concepts: {', '.join(wt['concepts_not_understood'])}"), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.cell(0, 6, "No weak topics detected below the 60% threshold in this session.", new_x="LMARGIN", new_y="NEXT")

    # 6. Personalized Recommendations
    section_heading("6. Personalized Recommendations")
    for rec in recs:
        if pdf.get_y() > 250:
            pdf.add_page()
        pdf.set_font("Helvetica", "B", 9.2)
        pdf.set_text_color(5, 150, 105)
        pdf.cell(0, 6, _pdf_safe(f"Topic: {rec['topic']}  |  Recommended Next Difficulty: {rec['recommended_difficulty']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_text_color(30, 41, 59)
        for act in rec.get("suggested_practice_areas", []):
            pdf.multi_cell(0, 5, _pdf_safe(f"  - {act}"), new_x="LMARGIN", new_y="NEXT")

    # 7. Strength Analysis
    section_heading("7. Strength Analysis")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(30, 41, 59)
    for item in strengths.get("key_strengths", []):
        pdf.multi_cell(0, 5, _pdf_safe(f"+ {item}"), new_x="LMARGIN", new_y="NEXT")

    # 8. Overall Improvement Plan
    section_heading("8. Overall Improvement Plan")
    for step in plan:
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(0, 5.2, _pdf_safe(f"{step['priority']}: {step['topic']} ({step['current_percentage']}%) - {step['action']}"), new_x="LMARGIN", new_y="NEXT")

    # 9. Final Summary
    section_heading("9. Final Executive Summary")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(0, 5.2, _pdf_safe(f"Overview: {f_sum.get('overview', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5.2, _pdf_safe(f"Strongest Skills: {f_sum.get('strongest_skills', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5.2, _pdf_safe(f"Weakest Skills: {f_sum.get('weakest_skills', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5.2, _pdf_safe(f"Recommended Next Steps: {f_sum.get('next_steps', '')}"), new_x="LMARGIN", new_y="NEXT")

    buf = BytesIO()
    pdf.output(buf)
    return buf.getvalue()
