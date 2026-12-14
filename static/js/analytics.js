/**
 * Performance Analytics Page Controller
 * Renders rubric averages radar/bar, topic mastery progress bars, and score trends.
 */

document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("analytics-root");
  if (!root) return;

  let cached = null;
  let rubricChart = null;
  let trendChart = null;

  function drawCharts(data) {
    if (!window.Chart) return;
    const colors = PrepMate.getChartColors();
    const rub = data.rubric_averages || {};

    const rubCanvas = document.getElementById("rubric-radar-chart");
    if (rubCanvas) {
      if (rubricChart) rubricChart.destroy();
      rubricChart = new Chart(rubCanvas, {
        type: "bar",
        data: {
          labels: ["Correctness (40%)", "Relevance (25%)", "Completeness (20%)", "Clarity (15%)"],
          datasets: [
            {
              label: "Average Criterion Score (/10)",
              data: [rub.correctness || 0, rub.relevance || 0, rub.completeness || 0, rub.clarity || 0],
              backgroundColor: colors.accent,
              borderRadius: 8,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: { min: 0, max: 10, grid: { color: colors.grid }, ticks: { color: colors.tick } },
            x: { grid: { display: false }, ticks: { color: colors.tick } },
          },
          plugins: { legend: { labels: { color: colors.text } } },
        },
      });
    }

    const trCanvas = document.getElementById("analytics-trend-chart");
    if (trCanvas) {
      if (trendChart) trendChart.destroy();
      const trends = data.score_trends || [];
      trendChart = new Chart(trCanvas, {
        type: "line",
        data: {
          labels: trends.length ? trends.map((t) => `#${t.session_id} (${t.date})`) : ["No Data"],
          datasets: [
            {
              label: "Overall Percentage (%)",
              data: trends.length ? trends.map((t) => t.percentage) : [0],
              borderColor: colors.accent,
              backgroundColor: colors.accentSoft,
              fill: true,
              tension: 0.3,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: { min: 0, max: 100, grid: { color: colors.grid }, ticks: { color: colors.tick } },
            x: { grid: { color: colors.grid }, ticks: { color: colors.tick } },
          },
          plugins: { legend: { labels: { color: colors.text } } },
        },
      });
    }
  }

  PrepMate.apiFetch("/api/performance")
    .then((data) => {
      cached = data;
      const rub = data.rubric_averages || {};
      document.getElementById("analytics-answers-count").textContent = rub.total_answers || 0;
      document.getElementById("analytics-avg-pct").textContent = `${data.summary.average_percentage || 0}%`;
      document.getElementById("analytics-next-diff").textContent = data.summary.recommended_next_difficulty || "Medium";

      const listEl = document.getElementById("analytics-topic-bars");
      const topics = data.topic_performance || [];
      if (topics.length) {
        listEl.innerHTML = topics
          .map((t) => {
            const fillCls = t.average_percentage < 60 ? "danger" : t.average_percentage < 75 ? "warning" : "";
            const badgeCls =
              t.performance_status === "Weak"
                ? "badge-danger"
                : t.performance_status === "Developing"
                ? "badge-warning"
                : "badge-success";
            return `
              <div style="margin-bottom:1rem;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;">
                  <span><strong>${PrepMate.escapeHtml(t.topic)}</strong> <small class="form-hint">(${t.attempts} evaluated answers)</small></span>
                  <span>
                    <span class="badge ${badgeCls}">${PrepMate.escapeHtml(t.performance_status)}</span>
                    <strong style="margin-left:0.5rem;">${t.average_percentage}%</strong>
                  </span>
                </div>
                <div class="progress-track">
                  <div class="progress-fill ${fillCls}" style="width:${t.average_percentage}%"></div>
                </div>
              </div>
            `;
          })
          .join("");
      } else {
        listEl.innerHTML = `<p class="form-hint">Complete at least one interview to populate topic-wise analytics.</p>`;
      }

      drawCharts(data);
    })
    .catch((err) => PrepMate.showToast(err.message, "error"));

  window.addEventListener("prepmate:theme-changed", () => {
    if (cached) drawCharts(cached);
  });
});
