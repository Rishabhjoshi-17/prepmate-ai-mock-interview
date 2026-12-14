"""Weak-topic identification and personalized recommendation engine."""

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from flask import current_app
from models import db
from models.interview import CandidateAnswer, InterviewQuestion, InterviewSession
from models.performance import Recommendation, TopicPerformance
from services.ai_service import call_llm_json
from services.scoring import classify_topic_status


def _recommend_next_difficulty(avg_score_out_of_10: float) -> str:
    """Gradually scale difficulty upward as candidate performance improves."""
    if avg_score_out_of_10 >= 8.5:
        return "Advanced"
    if avg_score_out_of_10 >= 7.5:
        return "Hard"
    if avg_score_out_of_10 >= 5.5:
        return "Medium"
    if avg_score_out_of_10 >= 4.0:
        return "Easy"
    return "Beginner"


def refresh_user_performance_and_recommendations(user_id: int) -> dict:
    """
    Recompute TopicPerformance and personalized Recommendations for a user
    strictly from stored CandidateAnswer & InterviewSession database records.
    """
    rows = (
        db.session.query(CandidateAnswer, InterviewQuestion, InterviewSession)
        .join(InterviewQuestion, CandidateAnswer.question_id == InterviewQuestion.id)
        .join(InterviewSession, CandidateAnswer.session_id == InterviewSession.id)
        .filter(InterviewSession.user_id == user_id)
        .all()
    )

    records = []
    topic_missing = defaultdict(Counter)
    topic_mistakes = defaultdict(list)

    for answer, question, session in rows:
        t_name = question.topic.strip()
        records.append({"topic": t_name, "final_score": float(answer.final_score)})
        for mc in answer._parse_json_list(answer.missing_concepts):
            topic_missing[t_name][mc] += 1
        for mk in answer._parse_json_list(answer.mistakes):
            topic_mistakes[t_name].append(mk)

    # Clear and rebuild user's TopicPerformance rows cleanly
    TopicPerformance.query.filter_by(user_id=user_id).delete()
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    weak_threshold = float(current_app.config.get("WEAK_TOPIC_THRESHOLD_PERCENT", 60.0))
    weak_topics = []
    strong_topics = []
    all_topic_perfs = []

    if records:
        df = pd.DataFrame(records)
        grouped = df.groupby("topic", sort=False)["final_score"].agg(["count", "mean"]).reset_index()
        topic_stats = grouped.to_dict("records")
    else:
        topic_stats = []

    for row in topic_stats:
        topic = row["topic"]
        attempts = int(row["count"])
        avg_score = round(float(np.mean([row["mean"]])), 2)
        avg_pct = round(avg_score * 10.0, 1)
        status = classify_topic_status(avg_pct, attempts)

        perf = TopicPerformance(
            user_id=user_id,
            topic=topic,
            average_score=avg_score,
            average_percentage=avg_pct,
            attempts=attempts,
            performance_status=status,
            last_updated=now,
        )
        db.session.add(perf)
        all_topic_perfs.append(perf)

        top_missing = [item for item, _ in topic_missing[topic].most_common(4)]
        if avg_pct < weak_threshold:
            weak_topics.append(
                {
                    "topic": topic,
                    "average_score": avg_score,
                    "average_percentage": avg_pct,
                    "attempts": attempts,
                    "missing_concepts": top_missing,
                    "mistakes": topic_mistakes[topic][:3],
                    "reliability_note": (
                        "Based on initial attempt — more practice recommended for higher confidence."
                        if attempts < 2
                        else f"Consistent pattern across {attempts} evaluated responses."
                    ),
                }
            )
        elif avg_pct >= 75.0:
            strong_topics.append(
                {
                    "topic": topic,
                    "average_score": avg_score,
                    "average_percentage": avg_pct,
                    "attempts": attempts,
                }
            )

    weak_topics.sort(key=lambda x: x["average_percentage"])
    strong_topics.sort(key=lambda x: x["average_percentage"], reverse=True)

    # Rebuild personalized Recommendations
    Recommendation.query.filter_by(user_id=user_id).delete()
    generated_recs = []

    if weak_topics:
        for priority_idx, wt in enumerate(weak_topics[:5], start=1):
            t = wt["topic"]
            missing_list = wt["missing_concepts"]
            next_diff = _recommend_next_difficulty(wt["average_score"])

            actions = _build_topic_actions(t, missing_list, wt["average_percentage"], next_diff)
            summary = (
                f"Weak Topic Detected: {t} ({wt['average_percentage']}% avg). "
                + (
                    f"Key concepts missed: {', '.join(missing_list[:3])}."
                    if missing_list
                    else "Practice deeper explanation and practical examples."
                )
            )
            rec = Recommendation(
                user_id=user_id,
                topic=t,
                recommendation_text=summary,
                recommended_actions=json.dumps(actions),
                recommended_difficulty=next_diff,
                priority=priority_idx,
                created_at=now,
            )
            db.session.add(rec)
            generated_recs.append(rec)
    elif all_topic_perfs:
        # User is performing well across topics: recommend advancing difficulty
        lowest_perf = min(all_topic_perfs, key=lambda p: p.average_percentage)
        next_diff = _recommend_next_difficulty(lowest_perf.average_score)
        actions = [
            f"Attempt a {next_diff}-level mock interview focusing on {lowest_perf.topic}.",
            "Include real-world edge cases, trade-offs, and scalability details in answers.",
            "Explore new complementary topics for your target role.",
        ]
        rec = Recommendation(
            user_id=user_id,
            topic=lowest_perf.topic,
            recommendation_text=(
                f"Solid performance across attempted topics! Next focus: elevate {lowest_perf.topic} "
                f"({lowest_perf.average_percentage}%) by stepping up to {next_diff} difficulty."
            ),
            recommended_actions=json.dumps(actions),
            recommended_difficulty=next_diff,
            priority=1,
            created_at=now,
        )
        db.session.add(rec)
        generated_recs.append(rec)

    db.session.commit()

    return {
        "topic_performances": [p.to_dict() for p in all_topic_perfs],
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "recommendations": [r.to_dict() for r in generated_recs],
    }


def _build_topic_actions(topic: str, missing_concepts: list, avg_pct: float, next_diff: str) -> list:
    """Create concrete actionable study steps for a weak topic (AI-assisted or local)."""
    ai_res = call_llm_json(
        'Generate 4 concise actionable interview study steps for a weak topic. Return JSON: {"actions": ["step 1", "step 2", "step 3", "step 4"]}',
        f"Topic: {topic}\nAverage Score: {avg_pct}%\nMissing Concepts: {', '.join(missing_concepts)}\nRecommended Difficulty: {next_diff}",
    )
    if isinstance(ai_res, dict) and isinstance(ai_res.get("actions"), list):
        clean = [str(a).strip() for a in ai_res["actions"] if str(a).strip()]
        if len(clean) >= 3:
            return clean[:4]

    actions = []
    if missing_concepts:
        actions.append(f"Revise core concepts in {topic}: {', '.join(missing_concepts[:3])}.")
    else:
        actions.append(f"Review the core principles and definitions of {topic}.")
    actions.append(f"Practice explaining {topic} using a clear structure: definition, how it works, and a real-world example.")
    if missing_concepts and len(missing_concepts) > 1:
        actions.append(f"Write short reference notes comparing {missing_concepts[0]} and {missing_concepts[1]}.")
    else:
        actions.append(f"Solve 3–5 targeted practice questions on {topic} and compare against reference answers.")
    actions.append(f"Attempt a {next_diff}-difficulty mock interview focusing specifically on {topic}.")
    return actions
