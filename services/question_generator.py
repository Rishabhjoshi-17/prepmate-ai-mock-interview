"""Interview question generator supporting Live AI Mode and Local Demo Mode."""

import json
import os
import random
from config import BASE_DIR
from services.ai_service import call_llm_json

QUESTION_BANK_PATH = os.path.join(BASE_DIR, "data", "question_bank.json")

_BANK_CACHE = None


def _load_question_bank() -> list:
    global _BANK_CACHE
    if _BANK_CACHE is None:
        try:
            with open(QUESTION_BANK_PATH, "r", encoding="utf-8") as fh:
                _BANK_CACHE = json.load(fh)
        except (OSError, ValueError):
            _BANK_CACHE = []
    return _BANK_CACHE


# Difficulty-calibrated pedagogical templates for any custom job role and topic
_TEMPLATES = {
    "Technical": {
        "Beginner": [
            (
                "As a {role}, what is {topic}, and where is it commonly used in day-to-day tasks?",
                "{topic} is a foundational capability for a {role} used to solve core workflow tasks accurately. A strong answer defines {topic}, explains its primary purpose in {role} work, and provides a concrete entry-level example.",
                ["definition of {topic}", "core purpose", "practical {role} example", "basic terminology"],
            ),
            (
                "Walk through a basic example of applying {topic} in a {role} project.",
                "Applying {topic} in a {role} workflow involves identifying the input requirements, choosing the right standard technique or tool within {topic}, executing the step cleanly, and verifying the output against expectations.",
                ["input requirements", "standard technique", "execution steps", "output verification"],
            ),
        ],
        "Easy": [
            (
                "What are the core building blocks or best practices of {topic} that a {role} should follow?",
                "Effective use of {topic} relies on clear structure, adherence to industry standards, avoiding common beginner pitfalls, and validating results before delivery in {role} projects.",
                ["core components", "best practices", "common pitfalls", "validation"],
            ),
            (
                "Describe a common mistake beginners make with {topic} and how you prevent it as a {role}.",
                "A common mistake in {topic} is skipping edge-case validation or misapplying default settings. It is prevented by testing assumptions early, reviewing requirements, and following structured checklists.",
                ["common mistake", "root cause", "prevention strategy", "edge-case checks"],
            ),
        ],
        "Medium": [
            (
                "How would you troubleshoot or optimize a slow or failing workflow involving {topic} in a {role} environment?",
                "Troubleshooting {topic} requires isolating the bottleneck through logs, metrics, or reproducible test cases, identifying root causes rather than symptoms, applying targeted optimization, and verifying measurable improvement.",
                ["isolate bottleneck", "diagnostics and metrics", "root cause analysis", "targeted optimization", "verify improvement"],
            ),
            (
                "Compare two common approaches or techniques within {topic} and explain when a {role} should choose each.",
                "Different approaches in {topic} involve trade-offs between simplicity, performance, scalability, and maintainability. A {role} selects the approach based on project constraints, data or workload scale, and team standards.",
                ["approach comparison", "trade-offs", "performance vs maintainability", "selection criteria"],
            ),
            (
                "Explain a real-world scenario where {topic} directly impacted the outcome of a {role} deliverable.",
                "In real-world {role} work, applying {topic} systematically helps turn ambiguous requirements into reliable, measurable outcomes by balancing technical accuracy, stakeholder expectations, and edge-case handling.",
                ["real-world scenario", "technical application", "trade-offs", "measurable outcome"],
            ),
        ],
        "Hard": [
            (
                "Design a scalable, fault-tolerant approach for handling edge cases and high load in {topic} for a {role} team.",
                "A scalable {topic} design anticipates failure modes, enforces strict validation and modularity, monitors key latency/error metrics, and separates bottlenecks so the system degrades gracefully under heavy load.",
                ["scalability", "fault tolerance", "edge-case handling", "monitoring metrics", "modular design"],
            ),
            (
                "What subtle architectural or implementation trade-offs arise when scaling {topic} in production?",
                "Scaling {topic} in production exposes trade-offs across throughput, accuracy, operational complexity, cost, and maintainability. Addressing them requires profiling real bottlenecks, automated testing, and incremental rollouts.",
                ["production trade-offs", "throughput vs accuracy", "operational complexity", "profiling bottlenecks", "testing strategy"],
            ),
        ],
        "Advanced": [
            (
                "If you were leading the architecture and standards for {topic} as a senior {role}, what governance, automation, and quality gates would you establish?",
                "Senior leadership in {topic} combines automated validation pipelines, clear architectural standards, observability metrics, peer review guidelines, and measurable KPIs to ensure long-term reliability across teams.",
                ["governance standards", "automation pipelines", "observability KPIs", "quality gates", "cross-team reliability"],
            ),
        ],
    },
    "Conceptual": {
        "Beginner": [
            (
                "In simple terms, why is {topic} important for a {role}, and how does it connect to overall business or project goals?",
                "{topic} helps a {role} deliver reliable, structured results by turning raw requirements into organized outputs, directly supporting team efficiency, accuracy, and stakeholder trust.",
                ["importance of {topic}", "connection to goals", "team efficiency", "accuracy"],
            ),
        ],
        "Easy": [
            (
                "Explain the key principles behind {topic} as if you were onboarding a junior {role}.",
                "Onboarding someone on {topic} starts with its core purpose, the fundamental terminology, how it fits into the end-to-end {role} workflow, and the primary rules that prevent errors.",
                ["core purpose", "key terminology", "workflow integration", "fundamental rules"],
            ),
        ],
        "Medium": [
            (
                "What are the main advantages and limitations of relying heavily on {topic} in {role} decision-making?",
                "{topic} provides structured consistency and repeatable insights, but over-reliance without domain context, data quality verification, or complementary checks can introduce blind spots and rigid decisions.",
                ["advantages", "limitations", "domain context", "verification checks", "balanced decision-making"],
            ),
            (
                "How do you evaluate whether a {topic} solution is truly effective versus merely adequate?",
                "Evaluating {topic} effectiveness requires defining clear success metrics upfront, testing against realistic edge cases, assessing maintainability, and confirming alignment with stakeholder objectives.",
                ["success metrics", "edge-case testing", "maintainability", "stakeholder alignment"],
            ),
        ],
        "Hard": [
            (
                "Describe a complex trade-off in {topic} where two best practices conflict, and explain how a {role} resolves it.",
                "In complex {topic} scenarios, principles like speed vs thoroughness or flexibility vs standardization often conflict. Resolving them requires quantifying impact, prioritizing critical constraints, and documenting the rationale.",
                ["conflicting principles", "impact analysis", "constraint prioritization", "documented rationale"],
            ),
        ],
        "Advanced": [
            (
                "How has modern tooling or industry evolution changed how a senior {role} approaches {topic} strategically?",
                "Modern automation and evolving industry standards have shifted {topic} from manual execution toward strategic design, governance, continuous evaluation, and cross-functional impact measurement.",
                ["industry evolution", "automation shift", "strategic governance", "continuous evaluation"],
            ),
        ],
    },
}


def _build_template_question(role: str, topic: str, difficulty: str, interview_type: str, variant_idx: int) -> dict:
    """Create a contextualized local template question when the static bank has no unused match."""
    if interview_type == "Mixed":
        chosen_type = "Technical" if variant_idx % 2 == 0 else "Conceptual"
    elif interview_type in ("Technical", "Conceptual"):
        chosen_type = interview_type
    else:
        chosen_type = "Technical"

    type_pool = _TEMPLATES.get(chosen_type, _TEMPLATES["Technical"])
    diff_pool = type_pool.get(difficulty) or type_pool.get("Medium")
    # Fallback to neighboring difficulties if only 1 template exists and we need variety
    if variant_idx >= len(diff_pool):
        all_candidates = list(diff_pool)
        for fallback_diff in ("Medium", "Easy", "Hard", "Beginner", "Advanced"):
            if fallback_diff != difficulty:
                all_candidates.extend(type_pool.get(fallback_diff, []))
        template = all_candidates[variant_idx % len(all_candidates)]
    else:
        template = diff_pool[variant_idx]

    q_tmpl, a_tmpl, concepts = template
    return {
        "topic": topic,
        "difficulty": difficulty,
        "question_text": q_tmpl.format(role=role, topic=topic),
        "expected_answer": a_tmpl.format(role=role, topic=topic),
        "key_concepts": [c.format(role=role, topic=topic) for c in concepts],
        "question_source": "local_template",
    }


def _allocate_topics(topics: list, total_questions: int, weak_topics: list = None) -> list:
    """Distribute question slots across selected topics, prioritizing weak topics when requested."""
    if not topics:
        topics = ["Core Fundamentals"]

    weak_set = {w.strip().lower() for w in (weak_topics or [])}
    ordered = sorted(topics, key=lambda t: (0 if t.strip().lower() in weak_set else 1))

    allocated = []
    # Give weak topics slightly higher weight if focus_weak_topics was enabled
    weighted_pool = []
    for t in ordered:
        weighted_pool.append(t)
        if t.strip().lower() in weak_set:
            weighted_pool.append(t)

    idx = 0
    while len(allocated) < total_questions:
        allocated.append(weighted_pool[idx % len(weighted_pool)])
        idx += 1
    return allocated


def _match_bank_questions(job_role: str, topic: str, difficulty: str, interview_type: str, used_texts: set) -> list:
    """Find best matching unused questions from curated local question bank."""
    bank = _load_question_bank()
    role_lower = job_role.lower()
    topic_lower = topic.lower()

    scored = []
    for item in bank:
        q_text = item.get("question_text", "").strip()
        if not q_text or q_text.lower() in used_texts:
            continue

        item_topic = item.get("topic", "").lower()
        item_roles = [r.lower() for r in item.get("roles", [])]
        item_diff = item.get("difficulty", "")
        item_type = item.get("interview_type", "")

        score = 0
        # Topic match is required or strong partial match
        if item_topic == topic_lower:
            score += 50
        elif topic_lower in item_topic or item_topic in topic_lower:
            score += 35
        elif any(tok in item_topic for tok in topic_lower.split() if len(tok) > 2):
            score += 20
        else:
            continue

        if any(r in role_lower or role_lower in r for r in item_roles):
            score += 25
        if item_diff.lower() == difficulty.lower():
            score += 20
        elif difficulty in ("Easy", "Beginner") and item_diff in ("Beginner", "Easy"):
            score += 10
        elif difficulty in ("Hard", "Advanced") and item_diff in ("Hard", "Advanced"):
            score += 10

        if interview_type == "Mixed" or item_type.lower() == interview_type.lower():
            score += 10

        scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in scored]


def generate_interview_questions(
    job_role: str,
    topics: list,
    difficulty: str,
    interview_type: str,
    total_questions: int,
    weak_topics: list = None,
) -> dict:
    """
    Generate the requested number of distinct interview questions.
    Returns {"questions": [...], "ai_mode_used": "live_ai"|"demo_local"}.
    """
    topics = [t.strip() for t in topics if t and t.strip()]
    if not topics:
        topics = ["Core Fundamentals"]

    weak_topics = weak_topics or []

    # 1. Try Live AI Mode
    system_prompt = (
        "You are a senior technical interviewer designing structured interview questions. "
        "Return strict JSON: "
        '{"questions": [{"topic": "...", "difficulty": "...", "question_text": "...", '
        '"expected_answer": "...", "key_concepts": ["concept 1", "concept 2", ...]}]}. '
        "Every question must have a clear reference answer (2-4 sentences) and 4-6 concise key concepts."
    )
    user_prompt = (
        f"Job Role: {job_role}\n"
        f"Selected Topics: {', '.join(topics)}\n"
        f"Difficulty: {difficulty}\n"
        f"Interview Type: {interview_type}\n"
        f"Number of Questions: {total_questions}\n"
    )
    if weak_topics:
        user_prompt += f"Prioritize slightly more coverage on weak topics: {', '.join(weak_topics)}\n"
    user_prompt += "Ensure all questions are distinct, non-repetitive, and practical."

    ai_data = call_llm_json(system_prompt, user_prompt)
    if isinstance(ai_data, dict) and isinstance(ai_data.get("questions"), list):
        valid_ai = []
        seen_q = set()
        for q in ai_data["questions"]:
            if not isinstance(q, dict):
                continue
            q_text = str(q.get("question_text", "")).strip()
            exp_ans = str(q.get("expected_answer", "")).strip()
            concepts = q.get("key_concepts", [])
            q_topic = str(q.get("topic") or topics[len(valid_ai) % len(topics)]).strip()
            if q_text and exp_ans and q_text.lower() not in seen_q:
                seen_q.add(q_text.lower())
                clean_concepts = [str(c).strip() for c in concepts if str(c).strip()][:7]
                if not clean_concepts:
                    clean_concepts = [q_topic, job_role]
                valid_ai.append(
                    {
                        "topic": q_topic,
                        "difficulty": difficulty,
                        "question_text": q_text,
                        "expected_answer": exp_ans,
                        "key_concepts": clean_concepts,
                        "question_source": "ai",
                    }
                )
        if len(valid_ai) >= total_questions:
            return {
                "questions": valid_ai[:total_questions],
                "ai_mode_used": "live_ai",
            }

    # 2. Local Demo Mode fallback: curated question bank + contextualized templates
    topic_slots = _allocate_topics(topics, total_questions, weak_topics)
    selected_questions = []
    used_texts = set()
    topic_variant_counter = {}

    for slot_topic in topic_slots:
        matches = _match_bank_questions(job_role, slot_topic, difficulty, interview_type, used_texts)
        if matches:
            chosen = matches[0]
            q_text = chosen["question_text"].strip()
            used_texts.add(q_text.lower())
            selected_questions.append(
                {
                    "topic": slot_topic,
                    "difficulty": chosen.get("difficulty", difficulty),
                    "question_text": q_text,
                    "expected_answer": chosen["expected_answer"].strip(),
                    "key_concepts": list(chosen.get("key_concepts", [])),
                    "question_source": "local_bank",
                }
            )
        else:
            v_idx = topic_variant_counter.get(slot_topic.lower(), 0)
            topic_variant_counter[slot_topic.lower()] = v_idx + 1
            tmpl_q = _build_template_question(job_role, slot_topic, difficulty, interview_type, v_idx)
            # Ensure uniqueness even if total_questions=15 on 1 topic
            while tmpl_q["question_text"].lower() in used_texts:
                v_idx += 1
                tmpl_q = _build_template_question(job_role, slot_topic, difficulty, interview_type, v_idx)
                tmpl_q["question_text"] = f"{tmpl_q['question_text']} (Scenario #{v_idx})"
            used_texts.add(tmpl_q["question_text"].lower())
            selected_questions.append(tmpl_q)

    random.shuffle(selected_questions)
    return {
        "questions": selected_questions[:total_questions],
        "ai_mode_used": "demo_local",
    }
