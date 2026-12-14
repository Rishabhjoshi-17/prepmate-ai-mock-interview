"""Standardized evaluation rubric scoring engine matching the PrepMate synopsis."""

from typing import Tuple


RUBRIC_WEIGHTS = {
    "correctness": 0.40,
    "relevance": 0.25,
    "completeness": 0.20,
    "clarity": 0.15,
}


def clamp_score(value: float, minimum: float = 0.0, maximum: float = 10.0) -> float:
    """Ensure a criterion score lies strictly within [0.0, 10.0]."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        numeric = 0.0
    return round(max(minimum, min(maximum, numeric)), 2)


def compute_final_score(
    correctness: float,
    relevance: float,
    completeness: float,
    clarity: float,
) -> Tuple[float, dict]:
    """
    Calculate weighted final score out of 10 using the synopsis rubric:
        Final Score = (Correctness * 0.40) + (Relevance * 0.25)
                    + (Completeness * 0.20) + (Clarity * 0.15)
    """
    c = clamp_score(correctness)
    r = clamp_score(relevance)
    comp = clamp_score(completeness)
    cl = clamp_score(clarity)

    final_score = (
        c * RUBRIC_WEIGHTS["correctness"]
        + r * RUBRIC_WEIGHTS["relevance"]
        + comp * RUBRIC_WEIGHTS["completeness"]
        + cl * RUBRIC_WEIGHTS["clarity"]
    )
    final_score = round(clamp_score(final_score), 2)

    return final_score, {
        "correctness_score": c,
        "relevance_score": r,
        "completeness_score": comp,
        "clarity_score": cl,
        "final_score": final_score,
        "percentage": round(final_score * 10.0, 1),
    }


def classify_performance(score_out_of_10: float) -> str:
    """Return human-readable performance tier from a score out of 10."""
    if score_out_of_10 >= 8.5:
        return "Excellent"
    if score_out_of_10 >= 7.5:
        return "Strong"
    if score_out_of_10 >= 6.0:
        return "Satisfactory"
    if score_out_of_10 >= 4.0:
        return "Needs Improvement"
    return "Weak"


def classify_topic_status(average_percentage: float, attempts: int) -> str:
    """Classify a topic's mastery status based on historical average and attempts."""
    if attempts <= 0:
        return "Insufficient Data"
    if average_percentage < 60.0:
        return "Weak"
    if average_percentage < 75.0:
        return "Developing"
    return "Strong"
