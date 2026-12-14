/**
 * Interactive Mock Interview Session Controller
 * Handles question navigation, answer character count, submission, immediate
 * animated rubric evaluation reveal, and interview completion.
 */

document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("interview-app");
  if (!root) return;

  const sessionId = parseInt(root.dataset.sessionId, 10);
  const qIndexLabel = document.getElementById("question-index-label");
  const qTopicBadge = document.getElementById("question-topic-badge");
  const qDiffBadge = document.getElementById("question-difficulty-badge");
  const qSourceBadge = document.getElementById("question-source-badge");
  const qTextEl = document.getElementById("question-text");
  const progressBar = document.getElementById("interview-progress-bar");
  const progressText = document.getElementById("interview-progress-text");

  const answerInput = document.getElementById("candidate-answer-input");
  const charCounter = document.getElementById("answer-char-counter");
  const modeWriteBtn = document.getElementById("mode-write-btn");
  const modeSpeakBtn = document.getElementById("mode-speak-btn");
  const speakBtnLabel = document.getElementById("speak-btn-label");
  const speechLangSelect = document.getElementById("speech-lang-select");
  const clearAnswerBtn = document.getElementById("clear-answer-btn");
  const voiceStatusBar = document.getElementById("voice-status-bar");
  const voiceStatusText = document.getElementById("voice-status-text");
  const voiceInterimText = document.getElementById("voice-interim-text");
  const stopSpeakBtn = document.getElementById("stop-speak-btn");

  const submitBtn = document.getElementById("submit-answer-btn");
  const prevBtn = document.getElementById("prev-question-btn");
  const nextBtn = document.getElementById("next-question-btn");
  const finishBtn = document.getElementById("finish-interview-btn");
  const endEarlyBtn = document.getElementById("end-interview-btn");
  const navDotsEl = document.getElementById("question-nav-dots");

  const evalPanel = document.getElementById("evaluation-result-panel");
  const endModal = document.getElementById("end-confirm-modal");
  const cancelEndBtn = document.getElementById("cancel-end-btn");
  const confirmEndBtn = document.getElementById("confirm-end-btn");

  let sessionData = null;
  let questions = [];
  let currentIndex = 0;

  // Speech-to-text state (Web Speech API)
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let isRecording = false;
  let manualStop = false;

  function updateVoiceUI(recording, statusMsg = "") {
    isRecording = recording;
    if (recording) {
      modeWriteBtn?.classList.remove("active-mode");
      modeSpeakBtn?.classList.add("recording-active");
      if (speakBtnLabel) speakBtnLabel.textContent = "Listening...";
      if (voiceStatusBar) voiceStatusBar.style.display = "flex";
      if (voiceStatusText) voiceStatusText.textContent = statusMsg || "Listening... speak your answer clearly";
    } else {
      modeWriteBtn?.classList.add("active-mode");
      modeSpeakBtn?.classList.remove("recording-active");
      if (speakBtnLabel) speakBtnLabel.textContent = "Speak";
      if (voiceStatusBar) voiceStatusBar.style.display = "none";
      if (voiceInterimText) voiceInterimText.textContent = "";
    }
  }

  function stopSpeechRecognition() {
    manualStop = true;
    if (recognition && isRecording) {
      try {
        recognition.stop();
      } catch (_) {
        // Ignore stop errors if already ended
      }
    }
    updateVoiceUI(false);
  }

  function startSpeechRecognition() {
    if (!SpeechRecognition) {
      PrepMate.showToast(
        "Voice dictation is not supported in this browser. Please use Chrome or Edge, or type your answer below.",
        "warning"
      );
      return;
    }

    if (isRecording) {
      stopSpeechRecognition();
      return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = speechLangSelect ? speechLangSelect.value : "en-IN";
    recognition.continuous = true;
    recognition.interimResults = true;
    manualStop = false;

    recognition.onstart = () => {
      updateVoiceUI(true);
    };

    recognition.onresult = (event) => {
      let interimTranscript = "";
      let finalChunk = "";

      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalChunk += transcript + " ";
        } else {
          interimTranscript += transcript;
        }
      }

      if (finalChunk.trim()) {
        const currentVal = answerInput.value;
        const needsSpace = currentVal.length > 0 && !/\s$/.test(currentVal);
        answerInput.value = currentVal + (needsSpace ? " " : "") + finalChunk.trim() + " ";
        charCounter.textContent = `${answerInput.value.length} characters`;
      }

      if (voiceInterimText) {
        voiceInterimText.textContent = interimTranscript ? `"${interimTranscript.trim()}"` : "";
      }
    };

    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        PrepMate.showToast("Microphone permission denied. Please allow mic access or type your answer.", "error");
        manualStop = true;
        updateVoiceUI(false);
      } else if (event.error === "no-speech") {
        if (voiceStatusText) voiceStatusText.textContent = "No speech detected yet — keep speaking...";
      } else if (event.error === "audio-capture") {
        PrepMate.showToast("No microphone found on this device.", "error");
        manualStop = true;
        updateVoiceUI(false);
      } else if (event.error !== "aborted") {
        PrepMate.showToast(`Voice recognition error: ${event.error}`, "warning");
        manualStop = true;
        updateVoiceUI(false);
      }
    };

    recognition.onend = () => {
      if (!manualStop && isRecording) {
        try {
          recognition.start();
          return;
        } catch (_) {
          // Fall through to clean UI reset
        }
      }
      updateVoiceUI(false);
    };

    try {
      recognition.start();
    } catch (err) {
      PrepMate.showToast("Could not start microphone dictation. Please try again.", "error");
      updateVoiceUI(false);
    }
  }

  function sourceLabel(src) {
    if (src === "ai") return "Live AI Generated";
    if (src === "local_bank") return "Curated Question Bank";
    return "Local Role-Topic Generator";
  }

  function renderNavDots() {
    navDotsEl.innerHTML = "";
    questions.forEach((q, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "option-btn";
      btn.style.padding = "0.35rem 0.7rem";
      if (idx === currentIndex) {
        btn.classList.add("active");
      } else if (q.answered) {
        btn.style.borderColor = "var(--success)";
        btn.style.color = "var(--success)";
      }
      btn.textContent = `Q${idx + 1}${q.answered ? " ✓" : ""}`;
      btn.addEventListener("click", () => {
        stopSpeechRecognition();
        currentIndex = idx;
        renderQuestion();
      });
      navDotsEl.appendChild(btn);
    });
  }

  function renderEvaluationPanel(evaluation) {
    if (!evaluation) {
      evalPanel.style.display = "none";
      evalPanel.innerHTML = "";
      return;
    }

    const finalScore = Number(evaluation.final_score || 0).toFixed(2);
    const pct = Math.round(Number(evaluation.final_score || 0) * 10);
    const badgeClass = pct >= 75 ? "badge-success" : pct >= 60 ? "badge-warning" : "badge-danger";

    const listHtml = (items, emptyText) =>
      items && items.length
        ? `<ul style="margin:0.35rem 0 0;padding-left:1.15rem;">${items
            .map((i) => `<li>${PrepMate.escapeHtml(i)}</li>`)
            .join("")}</ul>`
        : `<p class="form-hint" style="margin:0.25rem 0 0;">${emptyText}</p>`;

    evalPanel.style.display = "block";
    evalPanel.innerHTML = `
      <div class="card" style="border-color: var(--accent); margin-top: 1.25rem;">
        <div class="card-header">
          <h3 class="card-title"><i data-lucide="sparkles"></i> Answer Evaluation Breakdown</h3>
          <span class="badge ${badgeClass}" style="font-size:0.95rem;padding:0.35rem 0.85rem;">
            Final Score: ${finalScore} / 10 (${pct}%)
          </span>
        </div>

        <div class="grid-4" style="margin-bottom: 1rem;">
          <div class="stat-card">
            <span class="stat-label">Correctness (40%)</span>
            <span class="stat-value" style="font-size:1.3rem;">${evaluation.correctness_score}/10</span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Relevance (25%)</span>
            <span class="stat-value" style="font-size:1.3rem;">${evaluation.relevance_score}/10</span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Completeness (20%)</span>
            <span class="stat-value" style="font-size:1.3rem;">${evaluation.completeness_score}/10</span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Clarity (15%)</span>
            <span class="stat-value" style="font-size:1.3rem;">${evaluation.clarity_score}/10</span>
          </div>
        </div>

        <div style="margin-bottom: 0.9rem;">
          <strong>AI Feedback:</strong>
          <p style="margin:0.35rem 0 0;color:var(--text-secondary);">${PrepMate.escapeHtml(evaluation.feedback)}</p>
        </div>

        <div class="grid-2" style="margin-bottom: 0.9rem;">
          <div>
            <strong style="color:var(--success);">Positive Points</strong>
            ${listHtml(evaluation.positive_points, "Work on including key core concepts.")}
          </div>
          <div>
            <strong style="color:var(--danger);">Missing Concepts</strong>
            ${listHtml(evaluation.missing_concepts, "All expected key concepts were addressed.")}
          </div>
        </div>

        <div class="grid-2" style="margin-bottom: 0.9rem;">
          <div>
            <strong style="color:var(--warning);">Mistakes / Gaps</strong>
            ${listHtml(evaluation.mistakes, "No major factual mistakes flagged.")}
          </div>
          <div>
            <strong style="color:var(--accent-text);">Improvement Suggestions</strong>
            ${listHtml(evaluation.improvement_suggestions, "Keep practicing advanced scenarios.")}
          </div>
        </div>

        <div style="background:var(--bg-subtle);padding:0.9rem;border-radius:10px;border:1px solid var(--border-color);">
          <strong>Reference Answer:</strong>
          <p style="margin:0.35rem 0 0;color:var(--text-secondary);">${PrepMate.escapeHtml(evaluation.reference_answer || "")}</p>
        </div>
      </div>
    `;
    if (window.lucide) lucide.createIcons();
  }

  function renderQuestion() {
    if (!questions.length) return;
    const q = questions[currentIndex];
    const answeredCount = questions.filter((item) => item.answered).length;
    const pct = Math.round((answeredCount / questions.length) * 100);

    qIndexLabel.textContent = `Question ${currentIndex + 1} of ${questions.length}`;
    qTopicBadge.textContent = q.topic;
    qDiffBadge.textContent = q.difficulty;
    qSourceBadge.textContent = sourceLabel(q.question_source);
    qTextEl.textContent = q.question_text;

    progressBar.style.width = `${pct}%`;
    progressText.textContent = `${answeredCount}/${questions.length} Answered (${pct}%)`;

    answerInput.value = q.answer ? q.answer.answer_text : "";
    charCounter.textContent = `${answerInput.value.length} characters`;

    prevBtn.disabled = currentIndex === 0;
    nextBtn.disabled = !q.answered || currentIndex === questions.length - 1;

    if (q.answered) {
      submitBtn.innerHTML = `<i data-lucide="refresh-cw"></i> Re-submit & Re-evaluate`;
    } else {
      submitBtn.innerHTML = `<i data-lucide="send"></i> Submit Answer`;
    }

    finishBtn.style.display = answeredCount > 0 ? "inline-flex" : "none";
    renderNavDots();
    renderEvaluationPanel(q.answer);
    if (window.lucide) lucide.createIcons();
  }

  async function loadSession() {
    try {
      const data = await PrepMate.apiFetch(`/api/interview/session/${sessionId}`);
      sessionData = data.session;
      questions = sessionData.questions || [];
      if (questions.length === 0) {
        const gen = await PrepMate.apiFetch("/api/interview/generate", {
          method: "POST",
          body: JSON.stringify({ session_id: sessionId }),
        });
        questions = gen.session.questions || [];
      }
      const firstUnanswered = questions.findIndex((q) => !q.answered);
      currentIndex = firstUnanswered >= 0 ? firstUnanswered : 0;
      renderQuestion();
    } catch (err) {
      PrepMate.showToast(err.message, "error");
    }
  }

  answerInput.addEventListener("input", () => {
    charCounter.textContent = `${answerInput.value.length} characters`;
  });

  if (modeWriteBtn) {
    modeWriteBtn.addEventListener("click", () => {
      stopSpeechRecognition();
      answerInput.focus();
    });
  }

  if (modeSpeakBtn) {
    modeSpeakBtn.addEventListener("click", startSpeechRecognition);
  }

  if (stopSpeakBtn) {
    stopSpeakBtn.addEventListener("click", stopSpeechRecognition);
  }

  if (clearAnswerBtn) {
    clearAnswerBtn.addEventListener("click", () => {
      stopSpeechRecognition();
      answerInput.value = "";
      charCounter.textContent = "0 characters";
      answerInput.focus();
    });
  }

  if (speechLangSelect) {
    speechLangSelect.addEventListener("change", () => {
      if (isRecording) {
        stopSpeechRecognition();
        startSpeechRecognition();
      }
    });
  }

  submitBtn.addEventListener("click", async () => {
    stopSpeechRecognition();
    const q = questions[currentIndex];
    const text = answerInput.value.trim();
    if (!text) {
      PrepMate.showToast("Please write or speak your answer before submitting.", "warning");
      answerInput.focus();
      return;
    }

    submitBtn.disabled = true;
    submitBtn.innerHTML = `<span class="spinner"></span> Evaluating Answer...`;

    try {
      const res = await PrepMate.apiFetch("/api/interview/submit-answer", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          question_id: q.id,
          answer_text: text,
        }),
      });
      q.answered = true;
      q.answer = res.evaluation;
      PrepMate.showToast(`Evaluated! Score: ${res.evaluation.final_score}/10`, "success");
      renderQuestion();
    } catch (err) {
      PrepMate.showToast(err.message, "error");
    } finally {
      submitBtn.disabled = false;
    }
  });

  prevBtn.addEventListener("click", () => {
    if (currentIndex > 0) {
      stopSpeechRecognition();
      currentIndex--;
      renderQuestion();
    }
  });

  nextBtn.addEventListener("click", () => {
    if (currentIndex < questions.length - 1) {
      stopSpeechRecognition();
      currentIndex++;
      renderQuestion();
    }
  });

  async function completeInterview() {
    stopSpeechRecognition();
    finishBtn.disabled = true;
    confirmEndBtn.disabled = true;
    try {
      await PrepMate.apiFetch("/api/interview/complete", {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId }),
      });
      PrepMate.showToast("Interview completed! Generating your performance report...", "success");
      window.location.href = `/report/${sessionId}`;
    } catch (err) {
      PrepMate.showToast(err.message, "error");
      finishBtn.disabled = false;
      confirmEndBtn.disabled = false;
      endModal.classList.remove("open");
    }
  }

  finishBtn.addEventListener("click", completeInterview);
  endEarlyBtn.addEventListener("click", () => endModal.classList.add("open"));
  cancelEndBtn.addEventListener("click", () => endModal.classList.remove("open"));
  confirmEndBtn.addEventListener("click", () => {
    const anyAnswered = questions.some((q) => q.answered);
    if (anyAnswered) {
      completeInterview();
    } else {
      window.location.href = "/dashboard";
    }
  });

  loadSession();
});
