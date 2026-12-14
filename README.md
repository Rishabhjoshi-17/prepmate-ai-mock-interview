# PrepMate – Intelligent Mock Interview and Performance Evaluation System

PrepMate is an AI- and NLP-powered mock interview preparation and diagnostic analytics platform developed as an **MCA Semester III Research Project**. It integrates dynamic interview configuration, role-specific topic generation, question generation, automated rubric-based answer evaluation, weak-topic detection, personalized study recommendations, historical performance tracking, and downloadable PDF performance reports into a single cohesive web application.

---

## Core Research Objectives Implemented

1. **AI-Powered Mock Interview Platform**: End-to-end interactive web application built with Python Flask and SQLAlchemy.
2. **Flexible Job Role & Dynamic Topic Generation**: Supports *any* user-entered job role (technical or non-technical) with dynamic topic suggestions, custom topic additions, and relevance validation.
3. **Role-, Topic-, and Difficulty-Calibrated Questions**: Generates distinct questions across `Beginner`, `Easy`, `Medium`, `Hard`, and `Advanced` levels for `Technical`, `Conceptual`, and `Mixed` interviews.
4. **NLP & LLM Answer Analysis**: Evaluates natural-language candidate responses using semantic similarity, key-concept coverage, and LLM rubric analysis (when configured).
5. **Standardized Evaluation Rubric**:
   $$\text{Final Score} = (\text{Correctness} \times 0.40) + (\text{Relevance} \times 0.25) + (\text{Completeness} \times 0.20) + (\text{Clarity} \times 0.15)$$
6. **Weak-Topic Identification**: Automatically flags topics averaging below **60%** along with missed concepts and mistakes.
7. **Personalized Recommendations**: Generates actionable study steps and adaptive difficulty suggestions based on stored history.
8. **Relational Persistence**: Stores users, sessions, topics, questions, answers, topic mastery, recommendations, and performance reports in SQLite (with modular SQLAlchemy URI support for MySQL).
9. **Interactive Analytics & Dashboards**: Live Chart.js score progression, topic mastery bars, rubric averages, and complete interview history.
10. **9-Section Detailed Report & PDF Export**: Generates structured, printable, and downloadable PDF performance reports (`fpdf2`) for every completed session.
11. **Dual-Mode Architecture (Live AI + Local Demo Mode)**: Operates seamlessly with an OpenAI/Gemini API key or completely offline in Local Demo Mode.

> **Academic Scope Note**: PrepMate evaluates written natural-language interview responses. Real-time audio/speech recognition, facial expression analysis, and body-language tracking are outside the initial research scope.

---

## Technology Stack

- **Programming Language**: Python
- **Backend**: Flask
- **AI/NLP**: Large Language Model API, NLP libraries
- **Machine Learning**: Scikit-learn (`TfidfVectorizer` & `cosine_similarity`)
- **Database**: MySQL / SQLite with SQLAlchemy
- **Frontend**: HTML5, CSS3, JavaScript (Chart.js, Lucide Icons)
- **UI Framework**: JavaScript-based interface
- **API**: REST API
- **Data Processing**: Pandas, NumPy
- **PDF Generation**: `fpdf2`
- **Testing**: `pytest`

---

## Project Structure

```text
PrepMate/
├── app.py                      # Application factory & entry point
├── config.py                   # Environment, DB, rubric & threshold config
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variable template
├── README.md                   # Documentation
├── data/
│   └── question_bank.json      # Curated multi-domain question bank
├── models/
│   ├── __init__.py             # SQLAlchemy db instance
│   ├── user.py                 # User authentication & preferences
│   ├── interview.py            # Sessions, topics, questions, answers
│   └── performance.py          # Topic performance, recommendations, reports
├── routes/
│   ├── auth.py                 # Register, login, logout, profile API & pages
│   ├── interview.py            # Topics, configure, generate, live Q&A
│   ├── evaluation.py           # Answer evaluation & AI status APIs
│   ├── dashboard.py            # Dashboard, analytics, history API & pages
│   └── reports.py              # Report view & PDF download endpoints
├── services/
│   ├── ai_service.py           # Live AI (OpenAI/Gemini) + safe fallback
│   ├── topic_generator.py      # Dynamic role-based topic generator
│   ├── question_generator.py   # AI + curated bank + role/topic templates
│   ├── answer_evaluator.py     # NLP cosine similarity + concept rubric
│   ├── scoring.py              # Strict 40/25/20/15 weighted rubric math
│   ├── recommendation.py       # Weak-topic analysis & study actions
│   └── report_generator.py     # 9-section report builder & fpdf2 PDF export
├── templates/                  # 12 Jinja2 HTML pages
├── static/
│   ├── css/                    # style.css, light-theme.css, dark-theme.css
│   └── js/                     # theme.js, main.js, configuration.js, interview.js, dashboard.js, analytics.js
└── tests/                      # Automated pytest suite (TC1–TC18)
```

---

## Installation & Running in VS Code

1. **Open the `PrepMate` folder** in Visual Studio Code (`File -> Open Folder -> PrepMate`).
2. *(Optional)* Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Configure environment variables**:
   - Copy `.env.example` to `.env` (already pre-created for local Demo Mode).
   - Optionally add `OPENAI_API_KEY` or `GEMINI_API_KEY` in `.env` to activate **Live AI Mode**.
5. **Run the application**:
   ```powershell
   python app.py
   ```
6. Open your browser and visit: **http://127.0.0.1:5000**

---

## Database Setup

- The SQLite database (`instance/prepmate.db`) and all 8 relational tables are created **automatically** on application startup via `db.create_all()`.
- To migrate to **MySQL** in the future, install `pymysql` and set `DATABASE_URL` in `.env`:
  ```env
  DATABASE_URL=mysql+pymysql://username:password@localhost:3306/prepmate
  ```

---

## AI Mode vs Local Demo Mode

- **Local Demo Mode** (default when no API key is set): Uses local role-to-topic intelligence, the curated `data/question_bank.json`, contextualized role-topic question generation, and local NumPy TF-IDF cosine similarity + concept-coverage evaluation.
- **Live AI Mode**: Set `OPENAI_API_KEY` or `GEMINI_API_KEY` in `.env` and restart `python app.py`. If the external API times out or is unreachable, PrepMate automatically falls back to Local Demo Mode without crashing.
- The active mode is always shown transparently in the top navigation bar.

---

## Theme Switching (Light Mode & Black-Green Dark Mode)

- Use the **Dark Mode / Light Mode** toggle button in the top navigation bar (or **Profile & Settings**).
- Dark Mode features a deep black & charcoal palette with strategic emerald/neon-green highlights.
- Your theme selection is persisted in `localStorage` and synchronized with your user account in the database.

---

## PDF Report Generation

1. Complete any mock interview and click **Complete & View Report** (or open any past session from **Interview History**).
2. Review all 9 sections on `/report/<session_id>`.
3. Click **Download Report as PDF** to download `PrepMate_Report_Session_<id>.pdf`, or click **Print Report** for print-formatted output.

---

## Running Automated Tests (TC1 – TC18)

Run the full automated test suite with `pytest`:

```powershell
python -m pytest -v
```
