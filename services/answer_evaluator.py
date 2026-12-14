"""NLP & LLM Answer Evaluation Engine enforcing the PrepMate rubric."""

import math
import re
from collections import Counter
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine_similarity

from services.ai_service import call_llm_json
from services.scoring import compute_final_score, clamp_score

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "can", "to", "of", "in", "for", "on", "with",
    "at", "by", "from", "as", "into", "through", "about", "it", "its", "this",
    "that", "these", "those", "or", "and", "but", "if", "then", "so", "than",
    "such", "when", "where", "which", "who", "whom", "what", "how", "i", "we",
    "you", "they", "he", "she", "them", "their", "our", "your", "also", "very",
    "used", "use", "using", "make", "makes", "like", "just", "more", "most",
}

NO_KNOWLEDGE_PHRASES = (
    "i don't know", "i do not know", "dont know", "no idea", "not sure",
    "skip", "pass", "idk", "cannot answer", "can't answer", "nothing", "n/a",
)


def _normalize_stem(token: str) -> str:
    """Lightweight suffix stripping so related word forms match cleanly."""
    if len(token) <= 3:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("es") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
        return token[:-1]
    return token


def _tokenize(text: str, remove_stops: bool = True) -> list:
    raw = re.findall(r"[a-zA-Z0-9+#_]+", (text or "").lower())
    tokens = []
    for tok in raw:
        if remove_stops and tok in STOPWORDS:
            continue
        tokens.append(_normalize_stem(tok))
    return tokens


def _cosine_similarity(tokens_a: list, tokens_b: list) -> float:
    """Compute TF-IDF cosine similarity using Scikit-learn (with NumPy fallback)."""
    if not tokens_a or not tokens_b:
        return 0.0

    doc_a = " ".join(tokens_a)
    doc_b = " ".join(tokens_b)
    try:
        vectorizer = TfidfVectorizer(token_pattern=r"(?u)[a-zA-Z0-9+#_]+", ngram_range=(1, 2))
        tfidf_matrix = vectorizer.fit_transform([doc_a, doc_b])
        score = float(sklearn_cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0])
        return max(0.0, min(1.0, score))
    except ValueError:
        vocab = sorted(set(tokens_a) | set(tokens_b))
        if not vocab:
            return 0.0
        counts_a = Counter(tokens_a)
        counts_b = Counter(tokens_b)
        vec_a = np.zeros(len(vocab), dtype=float)
        vec_b = np.zeros(len(vocab), dtype=float)
        for idx, term in enumerate(vocab):
            df = (1 if counts_a[term] > 0 else 0) + (1 if counts_b[term] > 0 else 0)
            idf = math.log((2.0 + 1.0) / (df + 1.0)) + 1.0
            vec_a[idx] = counts_a[term] * idf
            vec_b[idx] = counts_b[term] * idf
        norm_a = np.linalg.norm(vec_a)
        norm_b = np.linalg.norm(vec_b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def _evaluate_concepts(answer_text: str, answer_tokens_set: set, key_concepts: list) -> tuple:
    """Check which expected key concepts were covered vs missed in the candidate response."""
    covered = []
    missing = []
    answer_lower = answer_text.lower()

    for concept in key_concepts:
        c_str = str(concept).strip()
        if not c_str:
            continue
        c_tokens = _tokenize(c_str, remove_stops=True)
        if not c_tokens:
            continue

        # Direct phrase match or high token overlap match (>= 60% of concept tokens)
        if c_str.lower() in answer_lower:
            covered.append(c_str)
            continue

        matched_count = sum(1 for t in c_tokens if t in answer_tokens_set)
        ratio = matched_count / len(c_tokens)
        if (len(c_tokens) == 1 and matched_count == 1) or (len(c_tokens) >= 2 and ratio >= 0.5):
            covered.append(c_str)
        else:
            missing.append(c_str)

    return covered, missing


def _evaluate_locally(
    question_text: str,
    expected_answer: str,
    key_concepts: list,
    candidate_answer: str,
    topic: str,
    job_role: str,
) -> dict:
    """
    Deterministic multi-signal local NLP answer evaluator.
    Combines TF-IDF cosine similarity, key-concept coverage, domain relevance,
    gibberish/uncertainty detection, and explanation clarity.
    """
    cleaned = (candidate_answer or "").strip()
    lower = cleaned.lower()
    raw_words = re.findall(r"[a-zA-Z0-9+#_]+", lower)

    # Check empty or explicit lack-of-knowledge response
    if len(raw_words) < 3 or any(phrase == lower or (len(raw_words) <= 10 and phrase in lower) for phrase in NO_KNOWLEDGE_PHRASES):
        final_score, scores = compute_final_score(1.0, 1.5, 0.5, 3.0)
        return {
            **scores,
            "positive_points": [],
            "missing_concepts": list(key_concepts) if key_concepts else [topic],
            "mistakes": ["Answer was missing, too brief, or indicated unfamiliarity with the concept."],
            "improvement_suggestions": [
                f"Review the core fundamentals of {topic} for the {job_role} role.",
                "Structure answers by defining the concept first, then explaining how and why it is used.",
            ],
            "feedback": (
                f"Your response did not provide enough technical substance on {topic}. "
                "Try explaining the core definition and at least one practical example."
            ),
            "reference_answer": expected_answer,
            "evaluation_source": "local_nlp",
        }

    # Check gibberish / low lexical diversity spam (e.g. "test test test test...")
    unique_ratio = len(set(raw_words)) / max(1, len(raw_words))
    if len(raw_words) >= 8 and unique_ratio < 0.25:
        final_score, scores = compute_final_score(1.0, 1.0, 1.0, 1.5)
        return {
            **scores,
            "positive_points": [],
            "missing_concepts": list(key_concepts) if key_concepts else [topic],
            "mistakes": ["Response contained excessive word repetition without meaningful explanation."],
            "improvement_suggestions": [
                f"Provide a clear, original explanation addressing the {topic} question directly."
            ],
            "feedback": "The submitted response appears repetitive and does not address the technical requirements of the question.",
            "reference_answer": expected_answer,
            "evaluation_source": "local_nlp",
        }

    ans_tokens = _tokenize(cleaned, remove_stops=True)
    exp_tokens = _tokenize(expected_answer, remove_stops=True)
    q_tokens = _tokenize(question_text, remove_stops=True)
    topic_tokens = _tokenize(topic, remove_stops=True)

    ans_set = set(ans_tokens)
    exp_set = set(exp_tokens)

    # 1. Semantic similarity against expected answer & question context
    sim_expected = _cosine_similarity(ans_tokens, exp_tokens)
    sim_question = _cosine_similarity(ans_tokens, q_tokens + topic_tokens)

    # 2. Key concept coverage
    concepts_list = key_concepts if key_concepts else [topic]
    covered, missing = _evaluate_concepts(cleaned, ans_set, concepts_list)
    concept_coverage = len(covered) / max(1, len(concepts_list))

    # 3. Domain token overlap with expected answer
    exp_overlap = len(ans_set & exp_set) / max(1, len(exp_set))

    # Detect off-topic / completely irrelevant answers
    combined_signal = (concept_coverage * 0.55) + (sim_expected * 0.30) + (exp_overlap * 0.15)
    is_irrelevant = combined_signal < 0.12 and sim_question < 0.12

    if is_irrelevant:
        correctness = clamp_score(1.5 + combined_signal * 10)
        relevance = clamp_score(1.5 + sim_question * 12)
        completeness = clamp_score(1.0 + concept_coverage * 8)
        clarity = clamp_score(4.5 if len(raw_words) >= 8 else 3.0)
    else:
        # Correctness (40%): driven by concept accuracy + semantic alignment with expected answer
        correctness = clamp_score(
            2.0 + (concept_coverage * 5.2) + (sim_expected * 3.8) + (exp_overlap * 1.8)
        )
        # Relevance (25%): alignment with question, topic, and expected concepts
        relevance = clamp_score(
            2.5 + (max(sim_expected, sim_question) * 4.5) + (concept_coverage * 3.5)
        )
        # Completeness (20%): proportion of expected concepts + substantive depth
        depth_bonus = min(1.5, len(set(ans_tokens)) / 20.0)
        completeness = clamp_score(
            1.5 + (concept_coverage * 6.8) + (exp_overlap * 1.4) + depth_bonus
        )
        # Clarity (15%): sentence structure, connectors, reasonable conciseness
        sentences = [s.strip() for s in re.split(r"[.!?]+", cleaned) if s.strip()]
        has_structure = len(sentences) >= 2 or len(raw_words) >= 15
        has_connectors = any(
            conn in lower for conn in ("because", "whereas", "for example", "such as", "therefore", "while", "however", "first", "which")
        )
        clarity_base = 5.0 + (1.8 if has_structure else 0.4) + (1.5 if has_connectors else 0.3) + min(1.5, unique_ratio * 2.0)
        # Don't award high clarity to off-topic gibberish
        clarity = clamp_score(min(clarity_base, max(5.5, correctness + 1.5)))

    final_score, scores = compute_final_score(correctness, relevance, completeness, clarity)

    # Build diagnostic feedback lists
    positive_points = []
    if covered:
        positive_points.append(f"Accurately addressed key concepts: {', '.join(covered[:4])}.")
    if sim_expected >= 0.40:
        positive_points.append("Demonstrated strong semantic alignment with the core technical answer.")
    if len(raw_words) >= 20 and not is_irrelevant:
        positive_points.append("Provided a structured explanation with sufficient context.")

    mistakes = []
    if is_irrelevant:
        mistakes.append(f"Response appears off-topic and does not address {topic} concepts asked in the question.")
    elif concept_coverage < 0.35:
        mistakes.append(f"Missed critical technical elements of {topic} required for a complete answer.")
    if len(raw_words) < 12 and concept_coverage < 0.7:
        mistakes.append("Explanation was too brief and lacked supporting reasoning or examples.")

    suggestions = []
    if missing:
        suggestions.append(f"Explicitly cover these missing concepts: {', '.join(missing[:4])}.")
    if final_score < 8.0:
        suggestions.append("Include a concrete practical example or comparison to strengthen completeness and clarity.")
    if not suggestions:
        suggestions.append("Excellent explanation. Keep practicing higher-difficulty edge cases in this topic.")

    if final_score >= 8.0:
        summary_feedback = (
            f"Strong response on {topic}. You clearly explained key principles"
            + (f" ({', '.join(covered[:3])})" if covered else "")
            + " with good accuracy and clarity."
        )
    elif final_score >= 5.5:
        summary_feedback = (
            f"Partially correct response on {topic}. You captured core ideas"
            + (f" ({', '.join(covered[:2])})" if covered else "")
            + ", but missed important technical details needed for a complete answer."
        )
    else:
        summary_feedback = (
            f"Needs improvement on {topic}. The answer missed key expected concepts"
            + (f" such as {', '.join(missing[:3])}" if missing else "")
            + ". Review the reference answer below and practice explaining the core mechanism."
        )

    return {
        **scores,
        "positive_points": positive_points,
        "missing_concepts": missing,
        "mistakes": mistakes,
        "improvement_suggestions": suggestions,
        "feedback": summary_feedback,
        "reference_answer": expected_answer,
        "evaluation_source": "local_nlp",
    }


def evaluate_candidate_answer(
    question_text: str,
    expected_answer: str,
    key_concepts: list,
    candidate_answer: str,
    topic: str,
    job_role: str,
    difficulty: str = "Medium",
) -> dict:
    """
    Evaluate a candidate's natural-language answer using the 40/25/20/15 rubric.
    Uses Live AI Mode when configured, with automatic fallback to Local NLP evaluation.
    """
    system_prompt = (
        "You are an objective, strict technical interview evaluator. "
        "Score the candidate answer on a 0-10 scale for four criteria: "
        "correctness (40%), relevance (25%), completeness (20%), clarity (15%). "
        "Be accurate: incorrect, irrelevant, or 'I don't know' answers must receive low scores (0-3). "
        "Partially correct answers must receive intermediate scores (4-7). "
        "Strong, accurate, complete answers receive high scores (8-10). "
        "Return strict JSON with keys: "
        "correctness_score (number), relevance_score (number), completeness_score (number), "
        "clarity_score (number), feedback (string), positive_points (array of strings), "
        "missing_concepts (array of strings), mistakes (array of strings), "
        "improvement_suggestions (array of strings)."
    )
    user_prompt = (
        f"Job Role: {job_role}\n"
        f"Topic: {topic}\n"
        f"Difficulty: {difficulty}\n"
        f"Question: {question_text}\n"
        f"Reference Answer: {expected_answer}\n"
        f"Expected Key Concepts: {', '.join(key_concepts or [])}\n"
        f"Candidate Answer: {candidate_answer}"
    )

    ai_eval = call_llm_json(system_prompt, user_prompt)
    if isinstance(ai_eval, dict) and "correctness_score" in ai_eval:
        try:
            final_score, scores = compute_final_score(
                ai_eval.get("correctness_score", 0),
                ai_eval.get("relevance_score", 0),
                ai_eval.get("completeness_score", 0),
                ai_eval.get("clarity_score", 0),
            )
            return {
                **scores,
                "feedback": str(ai_eval.get("feedback", "")).strip() or "Evaluation completed.",
                "positive_points": [str(x) for x in (ai_eval.get("positive_points") or []) if str(x).strip()],
                "missing_concepts": [str(x) for x in (ai_eval.get("missing_concepts") or []) if str(x).strip()],
                "mistakes": [str(x) for x in (ai_eval.get("mistakes") or []) if str(x).strip()],
                "improvement_suggestions": [str(x) for x in (ai_eval.get("improvement_suggestions") or []) if str(x).strip()],
                "reference_answer": expected_answer,
                "evaluation_source": "ai",
            }
        except (TypeError, ValueError):
            pass

    return _evaluate_locally(
        question_text=question_text,
        expected_answer=expected_answer,
        key_concepts=key_concepts or [],
        candidate_answer=candidate_answer,
        topic=topic,
        job_role=job_role,
    )
