/**
 * Interactive Interview Configuration Controller
 * Supports arbitrary custom job roles, dynamic topic suggestions, custom topic addition,
 * relevance validation, difficulty/type/count selection, and session creation.
 */

document.addEventListener("DOMContentLoaded", () => {
  const roleInput = document.getElementById("job-role-input");
  const fetchTopicsBtn = document.getElementById("fetch-topics-btn");
  const refreshTopicsBtn = document.getElementById("refresh-topics-btn");
  const suggestedTopicsEl = document.getElementById("suggested-topics-list");
  const selectedTopicsEl = document.getElementById("selected-topics-list");
  const topicSourceBadge = document.getElementById("topic-source-badge");
  const customTopicInput = document.getElementById("custom-topic-input");
  const addCustomTopicBtn = document.getElementById("add-custom-topic-btn");
  const topicValidationMsg = document.getElementById("topic-validation-msg");
  const focusWeakToggle = document.getElementById("focus-weak-toggle");
  const durationInput = document.getElementById("duration-minutes-input");
  const startInterviewBtn = document.getElementById("start-interview-btn");

  const summaryRole = document.getElementById("summary-role");
  const summaryTopics = document.getElementById("summary-topics");
  const summaryDifficulty = document.getElementById("summary-difficulty");
  const summaryType = document.getElementById("summary-type");
  const summaryCount = document.getElementById("summary-count");

  let suggestedTopics = [];
  let selectedTopics = [];
  let customTopicNames = new Set();
  let chosenDifficulty = "Medium";
  let chosenType = "Mixed";
  let chosenCount = 5;
  let debounceTimer = null;

  function updateSummary() {
    summaryRole.textContent = roleInput.value.trim() || "Not specified";
    summaryTopics.textContent = selectedTopics.length ? selectedTopics.join(", ") : "None selected";
    summaryDifficulty.textContent = chosenDifficulty;
    summaryType.textContent = `${chosenType} Interview`;
    summaryCount.textContent = `${chosenCount} Questions`;
  }

  function renderSuggestedTopics() {
    if (!suggestedTopics.length) {
      suggestedTopicsEl.innerHTML = `<span class="form-hint">Enter any job role above to generate tailored topic suggestions.</span>`;
      return;
    }
    suggestedTopicsEl.innerHTML = "";
    suggestedTopics.forEach((topic) => {
      const isSelected = selectedTopics.some((t) => t.toLowerCase() === topic.toLowerCase());
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `topic-chip ${isSelected ? "selected" : ""}`;
      chip.innerHTML = `<span>${PrepMate.escapeHtml(topic)}</span><span>${isSelected ? "✓" : "+"}</span>`;
      chip.addEventListener("click", () => toggleTopic(topic));
      suggestedTopicsEl.appendChild(chip);
    });
  }

  function renderSelectedTopics() {
    if (!selectedTopics.length) {
      selectedTopicsEl.innerHTML = `<span class="form-hint">Click suggested topics above or add your own custom topic below.</span>`;
      updateSummary();
      return;
    }
    selectedTopicsEl.innerHTML = "";
    selectedTopics.forEach((topic) => {
      const chip = document.createElement("span");
      chip.className = "topic-chip selected";
      const isCustom = customTopicNames.has(topic.toLowerCase());
      chip.innerHTML = `
        <span>${PrepMate.escapeHtml(topic)}${isCustom ? ' <small style="opacity:0.75">(custom)</small>' : ""}</span>
        <span class="chip-remove" title="Remove topic">×</span>
      `;
      chip.querySelector(".chip-remove").addEventListener("click", (e) => {
        e.stopPropagation();
        selectedTopics = selectedTopics.filter((t) => t.toLowerCase() !== topic.toLowerCase());
        renderSuggestedTopics();
        renderSelectedTopics();
      });
      selectedTopicsEl.appendChild(chip);
    });
    updateSummary();
  }

  function toggleTopic(topic) {
    const exists = selectedTopics.some((t) => t.toLowerCase() === topic.toLowerCase());
    if (exists) {
      selectedTopics = selectedTopics.filter((t) => t.toLowerCase() !== topic.toLowerCase());
    } else {
      selectedTopics.push(topic);
    }
    renderSuggestedTopics();
    renderSelectedTopics();
  }

  async function loadTopicsForRole(isRefresh = false) {
    const role = roleInput.value.trim();
    if (role.length < 2) {
      PrepMate.showToast("Please enter a job role (at least 2 characters).", "warning");
      return;
    }

    suggestedTopicsEl.innerHTML = `<div class="skeleton" style="height:36px;width:100%;"></div>`;
    try {
      const data = await PrepMate.apiFetch("/api/interview/topics", {
        method: "POST",
        body: JSON.stringify({
          job_role: role,
          exclude: isRefresh ? suggestedTopics : [],
        }),
      });
      suggestedTopics = data.topics || [];
      topicSourceBadge.textContent =
        data.source === "ai" ? "AI Role Suggestions" : "Dynamic Role Suggestions";
      topicSourceBadge.style.display = "inline-flex";

      // Auto-select top 3 suggested topics if none selected yet for convenience
      if (selectedTopics.length === 0 && suggestedTopics.length > 0 && !isRefresh) {
        selectedTopics = suggestedTopics.slice(0, 3);
      }
      renderSuggestedTopics();
      renderSelectedTopics();
      updateSummary();
    } catch (err) {
      suggestedTopicsEl.innerHTML = `<span class="form-hint">${PrepMate.escapeHtml(err.message)}</span>`;
    }
  }

  async function addCustomTopic() {
    const role = roleInput.value.trim();
    const custom = customTopicInput.value.trim();
    if (!role) {
      PrepMate.showToast("Please enter a job role first.", "warning");
      return;
    }
    if (!custom) return;

    try {
      const res = await PrepMate.apiFetch("/api/interview/validate-topic", {
        method: "POST",
        body: JSON.stringify({ job_role: role, topic: custom }),
      });

      topicValidationMsg.textContent = res.message;
      topicValidationMsg.style.color = res.is_relevant ? "var(--success)" : "var(--warning)";

      if (!selectedTopics.some((t) => t.toLowerCase() === custom.toLowerCase())) {
        selectedTopics.push(custom);
        customTopicNames.add(custom.toLowerCase());
      }
      if (!suggestedTopics.some((t) => t.toLowerCase() === custom.toLowerCase())) {
        suggestedTopics.push(custom);
      }
      customTopicInput.value = "";
      renderSuggestedTopics();
      renderSelectedTopics();
    } catch (err) {
      topicValidationMsg.textContent = err.message;
      topicValidationMsg.style.color = "var(--danger)";
    }
  }

  // Quick-fill role buttons
  document.querySelectorAll("[data-quick-role]").forEach((btn) => {
    btn.addEventListener("click", () => {
      roleInput.value = btn.dataset.quickRole;
      selectedTopics = [];
      customTopicNames.clear();
      loadTopicsForRole(false);
    });
  });

  roleInput.addEventListener("input", () => {
    updateSummary();
    clearTimeout(debounceTimer);
    if (roleInput.value.trim().length >= 3) {
      debounceTimer = setTimeout(() => {
        selectedTopics = [];
        loadTopicsForRole(false);
      }, 650);
    }
  });

  fetchTopicsBtn.addEventListener("click", () => {
    selectedTopics = [];
    loadTopicsForRole(false);
  });
  refreshTopicsBtn.addEventListener("click", () => loadTopicsForRole(true));
  addCustomTopicBtn.addEventListener("click", addCustomTopic);
  customTopicInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addCustomTopic();
    }
  });

  // Option Pill Buttons
  function bindOptionGroup(selector, onSelect) {
    const btns = document.querySelectorAll(selector);
    btns.forEach((btn) => {
      btn.addEventListener("click", () => {
        btns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        onSelect(btn.dataset.value);
        updateSummary();
      });
    });
  }

  bindOptionGroup("[data-difficulty-opt]", (val) => (chosenDifficulty = val));
  bindOptionGroup("[data-type-opt]", (val) => (chosenType = val));
  bindOptionGroup("[data-count-opt]", (val) => {
    chosenCount = parseInt(val, 10);
    if (durationInput) durationInput.value = chosenCount * 3;
  });

  // Start Interview: Configure -> Generate Questions -> Redirect
  startInterviewBtn.addEventListener("click", async () => {
    const role = roleInput.value.trim();
    if (role.length < 2) {
      PrepMate.showToast("Please enter the job role you are preparing for.", "error");
      roleInput.focus();
      return;
    }
    if (selectedTopics.length === 0) {
      PrepMate.showToast("Please select or add at least one topic.", "error");
      return;
    }

    startInterviewBtn.disabled = true;
    startInterviewBtn.innerHTML = `<span class="spinner"></span> Generating ${chosenCount} Questions...`;

    try {
      const cfgRes = await PrepMate.apiFetch("/api/interview/configure", {
        method: "POST",
        body: JSON.stringify({
          job_role: role,
          topics: selectedTopics,
          custom_topics: Array.from(customTopicNames),
          difficulty: chosenDifficulty,
          interview_type: chosenType,
          total_questions: chosenCount,
          duration_minutes: durationInput ? parseInt(durationInput.value || chosenCount * 3, 10) : chosenCount * 3,
          focus_weak_topics: focusWeakToggle ? focusWeakToggle.checked : false,
        }),
      });

      const sessionId = cfgRes.session.id;
      await PrepMate.apiFetch("/api/interview/generate", {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId }),
      });

      PrepMate.showToast("Interview ready! Launching session...", "success");
      window.location.href = `/interview/${sessionId}`;
    } catch (err) {
      PrepMate.showToast(err.message, "error");
      startInterviewBtn.disabled = false;
      startInterviewBtn.innerHTML = `<i data-lucide="play"></i> Start Mock Interview`;
      if (window.lucide) lucide.createIcons();
    }
  });

  // Pre-load topics if user already has a target role pre-filled
  if (roleInput.value.trim().length >= 2) {
    loadTopicsForRole(false);
  } else {
    updateSummary();
  }
});
