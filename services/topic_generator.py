"""Dynamic role-specific interview topic generator and relevance validator."""

import re
from services.ai_service import call_llm_json

# Curated role-to-topic knowledge base used as fallback and autocomplete hints
ROLE_TOPIC_MAP = {
    "data analyst": [
        "SQL", "Python", "Excel", "Statistics", "Data Cleaning",
        "Data Visualization", "Power BI", "Tableau", "Business Analytics",
        "Data Interpretation", "A/B Testing", "ETL Pipelines",
    ],
    "python developer": [
        "Python Fundamentals", "OOPs", "Data Structures", "Algorithms",
        "Exception Handling", "File Handling", "Modules and Packages",
        "Database Connectivity", "REST APIs", "Flask / Django",
        "Multithreading & AsyncIO", "Unit Testing",
    ],
    "web developer": [
        "HTML5", "CSS3", "JavaScript", "Responsive Design",
        "DOM Manipulation", "Frontend Frameworks", "Backend Development",
        "REST APIs", "Database Integration", "Web Security",
        "Browser Performance", "Authentication & Sessions",
    ],
    "full stack developer": [
        "HTML & CSS", "JavaScript / TypeScript", "Frontend Frameworks",
        "Backend Architecture", "REST & GraphQL APIs", "SQL & NoSQL Databases",
        "Authentication & Security", "State Management", "Testing & CI/CD",
        "System Design",
    ],
    "software developer": [
        "Data Structures", "Algorithms", "Object-Oriented Design",
        "Design Patterns", "Databases & SQL", "REST APIs",
        "Version Control (Git)", "Operating Systems", "Testing & Debugging",
        "System Design",
    ],
    "sql developer": [
        "SQL Joins", "Subqueries & CTEs", "Window Functions",
        "Database Normalization", "Indexing & Query Optimization",
        "Stored Procedures & Triggers", "Transactions & ACID",
        "Schema Design", "Data Integrity & Constraints", "Views & Materialized Views",
    ],
    "java developer": [
        "Core Java", "OOPs Concepts", "Collections Framework",
        "Exception Handling", "Multithreading & Concurrency",
        "JVM & Memory Management", "Java 8+ Streams & Lambdas",
        "Spring Boot", "JDBC & Hibernate", "RESTful Web Services",
    ],
    "data scientist": [
        "Python for Data Science", "Probability & Statistics", "Machine Learning",
        "Feature Engineering", "Regression & Classification",
        "Model Evaluation & Metrics", "Deep Learning Basics", "NLP Fundamentals",
        "SQL & Big Data", "Experiment Design",
    ],
    "machine learning engineer": [
        "Supervised & Unsupervised Learning", "Feature Engineering",
        "Neural Networks & Deep Learning", "Model Optimization & Regularization",
        "MLOps & Model Deployment", "Cross-Validation & Metrics",
        "Scikit-Learn / PyTorch", "Data Pipelines", "Overfitting & Bias-Variance",
        "Inference Latency & Scaling",
    ],
    "ai engineer": [
        "Large Language Models (LLMs)", "Prompt Engineering",
        "Retrieval-Augmented Generation (RAG)", "Natural Language Processing",
        "Vector Databases & Embeddings", "Fine-Tuning & PEFT",
        "AI Evaluation & Guardrails", "Model Serving & APIs",
        "Transformer Architecture", "AI Ethics & Safety",
    ],
    "cyber security analyst": [
        "Network Security", "OWASP Top 10", "Threat Detection & SIEM",
        "Incident Response", "Vulnerability Assessment", "Cryptography",
        "Identity & Access Management", "Penetration Testing Basics",
        "Firewalls & IDS/IPS", "Security Compliance & Risk",
    ],
    "cloud engineer": [
        "Cloud Architecture (AWS/Azure/GCP)", "IAM & Cloud Security",
        "Virtualization & Containers", "Docker & Kubernetes",
        "Infrastructure as Code", "Serverless Computing",
        "Cloud Networking & VPC", "Monitoring & Logging",
        "High Availability & Disaster Recovery", "Cost Optimization",
    ],
    "devops engineer": [
        "CI/CD Pipelines", "Docker & Containerization", "Kubernetes",
        "Linux Administration", "Infrastructure as Code (Terraform)",
        "Git & Branching Strategies", "Monitoring & Observability",
        "Cloud Services", "Scripting (Bash/Python)", "Site Reliability & Incident Management",
    ],
    "business analyst": [
        "Requirement Gathering", "BRD & FRD Documentation",
        "Stakeholder Management", "SQL & Data Analysis",
        "Process Modeling (BPMN)", "Agile & Scrum",
        "KPIs & Metrics Definition", "User Stories & Acceptance Criteria",
        "Gap Analysis", "Data Visualization",
    ],
    "digital marketing executive": [
        "SEO", "SEM & Paid Search", "Social Media Marketing",
        "Google Ads", "Content Marketing", "Email Marketing",
        "Google Analytics", "Keyword Research", "Campaign Optimization",
        "Conversion Rate Optimization",
    ],
    "hr executive": [
        "Talent Acquisition & Sourcing", "Behavioral Interviewing",
        "Employee Onboarding", "Performance Appraisal",
        "Employee Engagement & Retention", "HR Policies & Labor Compliance",
        "Conflict Resolution", "Compensation & Benefits",
        "HR Analytics", "Training & Development",
    ],
    "financial analyst": [
        "Financial Statement Analysis", "Financial Modeling",
        "Valuation (DCF & Multiples)", "Budgeting & Forecasting",
        "Excel & Pivot Tables", "Ratio Analysis", "Working Capital Management",
        "Risk Analysis", "Variance Analysis", "Corporate Finance",
    ],
    "ui/ux designer": [
        "User Research & Personas", "Information Architecture",
        "Wireframing & Prototyping", "Usability Testing",
        "Design Systems", "Accessibility (WCAG)", "Visual Hierarchy & Typography",
        "Interaction Design", "Figma Workflows", "Responsive UI Patterns",
    ],
    "qa engineer": [
        "Manual Testing & Test Cases", "STLC & Bug Life Cycle",
        "Automation Testing (Selenium/Playwright)", "API Testing",
        "Regression & Smoke Testing", "Performance Testing",
        "Test Planning & Strategy", "SQL for QA", "CI/CD Test Integration",
        "Defect Triage & Reporting",
    ],
}

POPULAR_ROLE_SUGGESTIONS = [
    "Data Analyst",
    "Python Developer",
    "Software Developer",
    "Web Developer",
    "SQL Developer",
    "Java Developer",
    "Data Scientist",
    "Machine Learning Engineer",
    "AI Engineer",
    "Cyber Security Analyst",
    "Cloud Engineer",
    "DevOps Engineer",
    "Business Analyst",
    "Digital Marketing Executive",
    "HR Executive",
    "Financial Analyst",
    "UI/UX Designer",
    "QA Engineer",
    "Full Stack Developer",
]

# Keyword clues for matching arbitrary role names to closest domain topics
KEYWORD_TOPIC_HINTS = {
    "sql": ["SQL Queries", "Database Design", "Query Optimization", "Transactions"],
    "database": ["Relational Modeling", "Normalization", "Indexing", "Backup & Recovery"],
    "data": ["Data Cleaning", "Data Analysis", "Statistics", "Data Visualization"],
    "python": ["Python Fundamentals", "Data Structures", "OOPs", "APIs & Libraries"],
    "java": ["Core Java", "OOPs", "Collections", "Concurrency"],
    "javascript": ["JavaScript ES6+", "Async Programming", "DOM & Browser APIs", "Testing"],
    "react": ["React Components & Hooks", "State Management", "Performance Optimization", "Routing"],
    "node": ["Node.js Event Loop", "Express & REST APIs", "Authentication", "Database Integration"],
    "android": ["Android Lifecycle", "Kotlin / Java", "UI Layouts & Jetpack", "Local Storage & APIs"],
    "mobile": ["Mobile UI/UX", "API Integration", "Offline Storage", "App Performance"],
    "ios": ["Swift Fundamentals", "UIKit / SwiftUI", "Memory Management (ARC)", "Networking"],
    "cloud": ["Cloud Architecture", "IAM & Security", "Containers & Orchestration", "Monitoring"],
    "security": ["Threat Modeling", "Vulnerability Management", "Access Control", "Incident Response"],
    "network": ["TCP/IP & OSI Model", "Routing & Switching", "DNS & HTTP", "Network Troubleshooting"],
    "ai": ["Machine Learning Basics", "LLM Prompting", "Model Evaluation", "AI Ethics"],
    "ml": ["Supervised Learning", "Feature Engineering", "Model Evaluation", "Overfitting Control"],
    "nlp": ["Text Preprocessing", "Embeddings & Semantics", "Classification Metrics", "Transformers"],
    "blockchain": ["Distributed Ledgers", "Smart Contracts", "Consensus Mechanisms", "Cryptographic Hashing"],
    "marketing": ["Audience Targeting", "Campaign Analytics", "Content Strategy", "Conversion Optimization"],
    "finance": ["Financial Statements", "Forecasting & Budgeting", "Risk Assessment", "Valuation"],
    "hr": ["Recruitment & Screening", "Employee Relations", "Performance Management", "Policy Compliance"],
    "design": ["User Research", "Wireframing", "Visual Hierarchy", "Usability Testing"],
    "product": ["Product Strategy", "Prioritization Frameworks", "User Research", "Metrics & KPIs"],
    "sales": ["Lead Qualification", "Consultative Selling", "Objection Handling", "CRM Pipeline"],
    "healthcare": ["Regulatory Compliance", "Patient Data Privacy", "Clinical Workflows", "Quality Assurance"],
    "embedded": ["Microcontrollers & C/C++", "RTOS Concepts", "Hardware Interfaces (SPI/I2C)", "Memory Constraints"],
    "robotics": ["Kinematics & Control", "Sensor Fusion", "ROS Architecture", "Path Planning"],
    "game": ["Game Loop & Physics", "Rendering Pipeline", "State Management", "Performance Profiling"],
}

STOP_ROLE_WORDS = {
    "junior", "senior", "lead", "associate", "intern", "trainee", "entry",
    "level", "executive", "manager", "specialist", "engineer", "developer",
    "analyst", "officer", "architect", "consultant", "coordinator", "head",
    "assistant", "staff", "principal", "the", "and", "for", "with", "of", "in",
}


def _clean_role(job_role: str) -> str:
    return re.sub(r"\s+", " ", (job_role or "").strip())


def _generate_local_topics(job_role: str) -> list:
    """Build dynamic topic suggestions locally for any job role, predefined or custom."""
    cleaned = _clean_role(job_role)
    lower = cleaned.lower()

    # 1. Exact or strong substring match against ROLE_TOPIC_MAP
    if lower in ROLE_TOPIC_MAP:
        return list(ROLE_TOPIC_MAP[lower])

    matched_topics = []
    seen_lower = set()

    def add_topic(t: str):
        key = t.strip().lower()
        if key and key not in seen_lower:
            seen_lower.add(key)
            matched_topics.append(t.strip())

    # Check partial role matches (e.g. "Junior Data Analyst" -> "data analyst")
    for role_key, topics in ROLE_TOPIC_MAP.items():
        if role_key in lower or lower in role_key:
            for t in topics:
                add_topic(t)

    # Check token/keyword matches (e.g. "Blockchain Security Auditor")
    tokens = re.findall(r"[a-zA-Z0-9+#./-]+", lower)
    for token in tokens:
        if token in KEYWORD_TOPIC_HINTS:
            for t in KEYWORD_TOPIC_HINTS[token]:
                add_topic(t)

    # 2. If it's a completely custom role with few/no keyword matches, synthesize role-specific topics
    if len(matched_topics) < 8:
        domain_terms = [
            w.capitalize()
            for w in re.findall(r"[a-zA-Z0-9+#-]+", cleaned)
            if w.lower() not in STOP_ROLE_WORDS and len(w) > 1
        ]
        domain_label = " ".join(domain_terms) if domain_terms else cleaned

        synthesized = [
            f"{domain_label} Core Fundamentals",
            f"{domain_label} Tools & Workflows",
            f"{domain_label} Best Practices",
            f"{domain_label} Problem Solving",
            f"{domain_label} Case Studies & Scenarios",
            f"{domain_label} Quality & Compliance",
            "Domain Metrics & KPIs",
            "Cross-Functional Communication",
            "Risk & Troubleshooting",
            "Industry Trends & Innovation",
        ]
        for t in synthesized:
            add_topic(t)

    return matched_topics[:12]


def generate_topics_for_role(job_role: str, exclude: list = None) -> dict:
    """
    Generate relevant interview topics for any user-entered job role.
    Uses Live AI Mode if available; falls back seamlessly to Local Demo Mode.
    """
    cleaned_role = _clean_role(job_role)
    if not cleaned_role:
        return {"topics": [], "source": "local", "job_role": ""}

    exclude_set = {e.strip().lower() for e in (exclude or []) if e and e.strip()}

    system_prompt = (
        "You are an expert technical and professional career coach. "
        "Given any job role, return 10 specific, interview-relevant topics in JSON format: "
        '{"topics": ["Topic 1", "Topic 2", ...]}. '
        "Topics must be concise (1-4 words), distinct, and directly tied to skills interviewed for that role."
    )
    user_prompt = f"Job Role: {cleaned_role}"
    if exclude_set:
        user_prompt += f"\nAvoid repeating these topics if possible: {', '.join(sorted(exclude_set))}"

    ai_result = call_llm_json(system_prompt, user_prompt)
    if isinstance(ai_result, dict) and isinstance(ai_result.get("topics"), list):
        valid = []
        seen = set()
        for item in ai_result["topics"]:
            if isinstance(item, str):
                t = item.strip()
                if 2 <= len(t) <= 60 and t.lower() not in seen:
                    seen.add(t.lower())
                    valid.append(t)
        if len(valid) >= 4:
            return {
                "job_role": cleaned_role,
                "topics": valid[:12],
                "source": "ai",
            }

    local_topics = _generate_local_topics(cleaned_role)
    if exclude_set:
        rotated = [t for t in local_topics if t.lower() not in exclude_set]
        if len(rotated) >= 4:
            local_topics = rotated + [t for t in local_topics if t.lower() in exclude_set]

    return {
        "job_role": cleaned_role,
        "topics": local_topics[:12],
        "source": "local",
    }


def validate_topic_relevance(job_role: str, topic: str) -> dict:
    """
    Validate that a custom or selected topic is meaningful and relevant to the job role.
    Returns {is_valid, is_relevant, message} without blocking legitimate custom topics.
    """
    cleaned_role = _clean_role(job_role)
    cleaned_topic = _clean_role(topic)

    if len(cleaned_topic) < 2:
        return {
            "is_valid": False,
            "is_relevant": False,
            "message": "Topic name must be at least 2 characters.",
        }

    # Reject obvious non-word gibberish
    if not re.search(r"[a-zA-Z]{2,}", cleaned_topic):
        return {
            "is_valid": False,
            "is_relevant": False,
            "message": "Please enter a valid topic name containing letters.",
        }

    # Try Live AI relevance check if available
    ai_res = call_llm_json(
        'Validate whether an interview topic is relevant to a job role. Reply in JSON: {"is_relevant": true/false, "reason": "short explanation"}',
        f"Job Role: {cleaned_role}\nTopic: {cleaned_topic}",
    )
    if isinstance(ai_res, dict) and isinstance(ai_res.get("is_relevant"), bool):
        return {
            "is_valid": True,
            "is_relevant": ai_res["is_relevant"],
            "message": ai_res.get("reason", "Topic validated against role."),
        }

    # Local relevance check: compare against generated role topics + universal professional topics
    suggested = [t.lower() for t in _generate_local_topics(cleaned_role)]
    t_lower = cleaned_topic.lower()
    universal_ok = {
        "communication", "problem solving", "system design", "git", "agile",
        "scrum", "project management", "leadership", "ethics", "analytics",
        "testing", "debugging", "security", "documentation", "databases", "sql",
        "python", "excel", "statistics", "apis", "cloud",
    }

    role_tokens = set(re.findall(r"[a-z0-9]+", cleaned_role.lower()))
    topic_tokens = set(re.findall(r"[a-z0-9]+", t_lower))

    is_matched = (
        any(t_lower in s or s in t_lower for s in suggested)
        or bool(topic_tokens & universal_ok)
        or bool(topic_tokens & role_tokens)
    )

    if is_matched:
        return {
            "is_valid": True,
            "is_relevant": True,
            "message": f"'{cleaned_topic}' aligns well with {cleaned_role}.",
        }

    # Check known completely unrelated keywords to give helpful warning (still allow if user confirms)
    off_domain_markers = {"cooking", "gardening", "horoscope", "astrology", "cricket", "football"}
    if topic_tokens & off_domain_markers:
        return {
            "is_valid": True,
            "is_relevant": False,
            "message": f"'{cleaned_topic}' appears unrelated to {cleaned_role}. You may replace it or keep it if intentional.",
        }

    return {
        "is_valid": True,
        "is_relevant": True,
        "message": f"Custom topic '{cleaned_topic}' accepted for {cleaned_role}.",
    }
