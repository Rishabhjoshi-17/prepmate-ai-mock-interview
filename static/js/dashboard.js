/**
 * Main Dashboard Controller: Loads live user statistics, score trend chart,
 * topic-wise bar chart, weak topics, recommendations, and recent sessions.
 */

document.addEventListener("DOMContentLoaded", () => {
  const dashRoot = document.getElementById("dashboard-root");
  if (!dashRoot) return;

  let cachedData = null;
  let trendChart = null;
  let topicChart = null;

  function renderCharts(data) {
    if (!window.Chart) return;
    const colors = PrepMate.getChartColors();

    const trendCanvas = document.getElementById("score-trend-chart");
    if (trendCanvas) {
      if (trendChart) trendChart.destroy();
      const trends = data.score_trends || [];
      trendChart = new Chart(trendCanvas, {
        type: "line",
        data: {
          labels: trends.length ? trends.map((t) => `${t.date} (#${t.session_id})`) : ["No Data"],
          datasets: [
            {
              label: "Interview Score (/10)",
              data: trends.length ? trends.map((t) => t.score) : [0],
              borderColor: colors.accent,
              backgroundColor: colors.accentSoft,
              fill: true,
              tension: 0.35,
              pointRadius: 4,
              pointBackgroundColor: colors.accent,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: { min: 0, max: 10, grid: { color: colors.grid }, ticks: { color: colors.tick } },
            x: { grid: { color: colors.grid }, ticks: { color: colors.tick } },
          },
          plugins: { legend: { labels: { color: colors.text } } },
        },
      });
    }

    const topicCanvas = document.getElementById("topic-bar-chart");
    if (topicCanvas) {
      if (topicChart) topicChart.destroy();
      const topics = data.topic_performance || [];
      topicChart = new Chart(topicCanvas, {
        type: "bar",
        data: {
          labels: topics.length ? topics.map((t) => t.topic) : ["No Topics Yet"],
          datasets: [
            {
              label: "Topic Mastery (%)",
              data: topics.length ? topics.map((t) => t.percentage || t.average_percentage) : [0],
              backgroundColor: topics.map((t) =>
                t.average_percentage < 60
                  ? colors.danger
                  : t.average_percentage < 75
                  ? colors.warning
                  : colors.accent
              ),
              borderRadius: 6,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { min: 0, max: 100, grid: { color: colors.grid }, ticks: { color: colors.tick } },
            y: { grid: { display: false }, ticks: { color: colors.tick } },
          },
          plugins: { legend: { display: false } },
        },
      });
    }
  }

  function renderDashboard(data) {
    cachedData = data;
    const s = data.summary || {};

    document.getElementById("stat-total-interviews").textContent = s.total_interviews ?? 0;
    document.getElementById("stat-avg-score").textContent = `${s.average_score ?? 0}/10`;
    document.getElementById("stat-highest-score").textContent = `${s.highest_score ?? 0}/10`;
    document.getElementById("stat-latest-score").textContent = `${s.latest_score ?? 0}/10`;

    const impEl = document.getElementById("stat-improvement");
    const impVal = Number(s.improvement_percentage || 0);
    impEl.textContent = `${impVal >= 0 ? "+" : ""}${impVal}% trend`;

    document.getElementById("stat-strongest-topic").textContent = s.strongest_topic
      ? `${s.strongest_topic.topic} (${s.strongest_topic.average_percentage}%)`
      : "Complete an interview";
    document.getElementById("stat-weakest-topic").textContent = s.weakest_topic
      ? `${s.weakest_topic.topic} (${s.weakest_topic.average_percentage}%)`
      : "None identified yet";

    // Weak Topics Panel
    const weakListEl = document.getElementById("weak-topics-panel");
    const weakTopics = data.weak_topics || [];
    if (weakTopics.length) {
      weakListEl.innerHTML = weakTopics
        .map(
          (w) => `
          <div style="margin-bottom:0.85rem;">
            <div style="display:flex;justify-content:space-between;font-size:0.88rem;margin-bottom:0.3rem;">
              <strong>${PrepMate.escapeHtml(w.topic)}</strong>
              <span class="badge badge-danger">${w.average_percentage}% (${w.attempts} Qs)</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill danger" style="width:${w.average_percentage}%"></div>
            </div>
          </div>
        `
        )
        .join("");
    } else {
      weakListEl.innerHTML = `<p class="form-hint">${
        s.total_interviews > 0
          ? "Great work! No topics are currently below the 60% weakness threshold."
          : "Complete a mock interview to detect weak topics automatically."
      }</p>`;
    }

    // Personalized Recommendations Panel
    const recsEl = document.getElementById("recommendations-panel");
    const recs = data.recommendations || [];
    if (recs.length) {
      recsEl.innerHTML = recs
        .slice(0, 3)
        .map(
          (r) => `
          <div style="padding:0.8rem;border:1px solid var(--border-color);border-radius:10px;margin-bottom:0.75rem;background:var(--bg-subtle);">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;">
              <strong>${PrepMate.escapeHtml(r.topic)}</strong>
              <span class="badge badge-accent">Next: ${PrepMate.escapeHtml(r.recommended_difficulty)}</span>
            </div>
            <p style="margin:0 0 0.45rem;font-size:0.86rem;color:var(--text-secondary);">${PrepMate.escapeHtml(r.recommendation_text)}</p>
            <ul style="margin:0;padding-left:1.1rem;font-size:0.83rem;color:var(--text-secondary);">
              ${(r.recommended_actions || []).slice(0, 3).map((a) => `<li>${PrepMate.escapeHtml(a)}</li>`).join("")}
            </ul>
          </div>
        `
        )
        .join("");
    } else {
      recsEl.innerHTML = `<p class="form-hint">Personalized study actions will appear here after your first evaluated interview.</p>`;
    }

    // Recent Interviews Table
    const recentEl = document.getElementById("recent-interviews-body");
    const recent = data.recent_interviews || [];
    if (recent.length) {
      recentEl.innerHTML = recent
        .map((sess) => {
          const scoreTxt = sess.overall_score !== null ? `${sess.overall_score}/10 (${sess.overall_percentage}%)` : "In Progress";
          const statusCls = sess.status === "completed" ? "badge-success" : "badge-warning";
          const actionBtns =
            sess.status === "completed"
              ? `<a href="/results/${sess.id}" class="btn btn-sm btn-secondary">Results</a>
                 <a href="/report/${sess.id}" class="btn btn-sm btn-secondary">Report</a>
                 <a href="/api/report/${sess.id}/pdf" class="btn btn-sm btn-primary">PDF</a>`
              : `<a href="/interview/${sess.id}" class="btn btn-sm btn-primary">Resume</a>`;
          return `
            <tr>
              <td><strong>${PrepMate.escapeHtml(sess.job_role)}</strong></td>
              <td>${PrepMate.escapeHtml((sess.topics || []).slice(0, 3).join(", "))}</td>
              <td><span class="badge badge-neutral">${PrepMate.escapeHtml(sess.difficulty)}</span></td>
              <td><strong>${scoreTxt}</strong></td>
              <td><span class="badge ${statusCls}">${PrepMate.escapeHtml(sess.status)}</span></td>
              <td style="display:flex;gap:0.4rem;flex-wrap:wrap;">${actionBtns}</td>
            </tr>
          `;
        })
        .join("");
    } else {
      recentEl.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:1.5rem;">No interviews attempted yet. Click "Start New Interview" to begin!</td></tr>`;
    }

    renderCharts(data);
  }

  PrepMate.apiFetch("/api/dashboard")
    .then(renderDashboard)
    .catch((err) => PrepMate.showToast(err.message, "error"));

  window.addEventListener("prepmate:theme-changed", () => {
    if (cachedData) renderCharts(cachedData);
  });
});
