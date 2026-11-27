const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
let toastTimer;

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

function showToast(message, type = "success") {
  const toast = $("#toast");
  if (!toast) return;
  toast.textContent = message;
  toast.className = `toast show ${type === "error" ? "toast-error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.className = "toast"; }, 3200);
}

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers }
  });
  if (response.status === 401) {
    window.location.href = "/login";
    throw new Error("Please sign in again.");
  }
  const data = response.status === 204 ? null : await response.json();
  if (!response.ok) throw new Error(data?.error || "Something went wrong. Please try again.");
  return data;
}

function makeChart(canvasId, config) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return null;
  Chart.defaults.font.size = 14;
  return new Chart(canvas, config);
}

async function loadDashboard() {
  const data = await api("/api/dashboard");
  $$("[data-metric]").forEach(node => {
    const value = data[node.dataset.metric];
    node.textContent = typeof value === "number" ? value.toLocaleString() : value;
  });
  const colors = ["#9a82f5", "#48bdd0", "#4b81e8", "#36b68a"];
  makeChart("performanceChart", {
    type: "bar",
    data: {
      labels: data.performance_distribution.map(item => item.label),
      datasets: [{ data: data.performance_distribution.map(item => item.count), backgroundColor: colors, borderRadius: 7, maxBarThickness: 42 }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#17243b", padding: 11 } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#7c8799", font: { family: "DM Sans", size: 13 } }, border: { display: false } },
        y: { beginAtZero: true, ticks: { precision: 0, color: "#9aa4b3", stepSize: 2 }, grid: { color: "#edf0f5" }, border: { display: false } }
      }
    }
  });
  const legend = $("#performanceLegend");
  if (legend) legend.innerHTML = data.performance_distribution.map((item, index) =>
    `<span><i style="background:${colors[index]}"></i>${escapeHTML(item.label)} <b>${item.count}</b></span>`).join("");
  const riskColors = ["#39b98b", "#f0ac48", "#ed7180"];
  makeChart("riskChart", {
    type: "doughnut",
    data: {
      labels: data.risk_distribution.map(item => item.label),
      datasets: [{ data: data.risk_distribution.map(item => item.count), backgroundColor: riskColors, borderColor: "#fff", borderWidth: 5, hoverOffset: 5 }]
    },
    options: {
      responsive: true, maintainAspectRatio: false, cutout: "72%",
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#17243b", padding: 11 } }
    }
  });
  const summary = $("#riskSummary");
  if (summary) summary.innerHTML = data.risk_distribution.map((item, index) =>
    `<span><i style="background:${riskColors[index]}"></i>${item.label}<b>${item.count}</b></span>`).join("");
  const high = $("#highRiskList");
  high.innerHTML = data.high_risk_students.length ? data.high_risk_students.map((student, index) =>
    `<div class="high-risk-row"><span class="rank-number">${String(index + 1).padStart(2, "0")}</span><span class="person-initial">${escapeHTML(student.name.slice(0, 1))}</span><span class="person-info"><strong>${escapeHTML(student.name)}</strong><small>${escapeHTML(student.student_id)} · ${student.attendance}% attendance</small></span><span class="risk-value">${student.probability}%</span></div>`
  ).join("") : `<div class="empty-inline">No high-risk indicators in the current records.</div>`;
  const recent = $("#recentActivity");
  recent.innerHTML = data.recent_students.length ? data.recent_students.map(student =>
    `<div class="activity-row"><span class="activity-dot"></span><span class="person-info"><strong>${escapeHTML(student.name)}</strong><small>${escapeHTML(student.student_id)} · Added to student records</small></span><time>${escapeHTML(student.created_at)}</time></div>`
  ).join("") : `<div class="empty-inline">No student activity yet.</div>`;
}

const fieldNames = [
  "student_id", "name", "age", "gender", "attendance", "previous_marks", "internal_marks",
  "assignment_completion", "study_hours", "backlogs", "previous_failures", "family_support",
  "internet_access", "financial_difficulty"
];

function formValues(form) {
  const values = {};
  const numeric = new Set(fieldNames.filter(name => !["student_id", "name", "gender"].includes(name)));
  for (const [key, value] of new FormData(form).entries()) {
    values[key] = numeric.has(key) ? Number(value) : value;
  }
  return values;
}

let studentsCache = [];
async function loadStudents() {
  const query = new URLSearchParams({
    q: $("#studentSearch")?.value.trim() || "",
    gender: $("#genderFilter")?.value || ""
  });
  studentsCache = await api(`/api/students?${query}`);
  const body = $("#studentTableBody");
  if (!body) return;
  $("#studentCount").textContent = studentsCache.length;
  $("#studentEmpty").hidden = studentsCache.length > 0;
  body.innerHTML = studentsCache.map(student => {
    const riskClass = student.risk.toLowerCase();
    return `<tr>
      <td><div class="table-person"><span class="person-initial">${escapeHTML(student.name.slice(0, 1))}</span><span class="person-info"><strong>${escapeHTML(student.name)}</strong><small>${escapeHTML(student.student_id)} · ${escapeHTML(student.gender)}</small></span></div></td>
      <td><span class="attendance-cell"><span class="mini-progress"><i style="width:${Math.max(0, Math.min(100, student.attendance))}%"></i></span>${student.attendance}%</span></td>
      <td>${student.previous_marks}%</td><td>${student.internal_marks}%</td><td><span class="backlog-cell">${student.backlogs}</span></td>
      <td><span class="risk-badge risk-${riskClass}">${escapeHTML(student.risk)}</span></td>
      <td><div class="row-actions"><button class="icon-button edit-student" data-id="${student.id}" aria-label="Edit ${escapeHTML(student.name)}" title="Edit">✎</button><button class="icon-button delete-student" data-id="${student.id}" aria-label="Delete ${escapeHTML(student.name)}" title="Delete">×</button></div></td>
    </tr>`;
  }).join("");
}

function openStudentModal(student = null) {
  const modal = $("#studentModal");
  const form = $("#studentForm");
  form.reset();
  $("#studentFormError").textContent = "";
  $("#studentModalTitle").textContent = student ? "Edit student" : "Add student";
  form.dataset.recordId = student?.id || "";
  if (student) {
    for (const name of fieldNames) {
      if (form.elements[name]) form.elements[name].value = student[name];
    }
  }
  modal.classList.add("is-open");
  modal.setAttribute("aria-hidden", "false");
  $("input", form)?.focus();
}

function closeStudentModal() {
  const modal = $("#studentModal");
  if (!modal) return;
  modal.classList.remove("is-open");
  modal.setAttribute("aria-hidden", "true");
}

function setupStudents() {
  const addButton = $("#addStudentButton");
  if (!addButton) return;
  addButton.addEventListener("click", () => openStudentModal());
  $("#studentSearch").addEventListener("input", () => {
    clearTimeout(window.studentSearchTimer);
    window.studentSearchTimer = setTimeout(() => loadStudents().catch(error => showToast(error.message, "error")), 180);
  });
  $("#genderFilter").addEventListener("change", () => loadStudents().catch(error => showToast(error.message, "error")));
  $$("[data-close-modal]").forEach(button => button.addEventListener("click", closeStudentModal));
  $("#studentModal").addEventListener("click", event => {
    if (event.target.id === "studentModal") closeStudentModal();
  });
  $("#studentForm").addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = $("#studentFormError");
    errorBox.textContent = "";
    try {
      const recordId = form.dataset.recordId;
      await api(recordId ? `/api/students/${recordId}` : "/api/students", {
        method: recordId ? "PUT" : "POST", body: JSON.stringify(formValues(form))
      });
      closeStudentModal();
      await loadStudents();
      showToast(recordId ? "Student record updated." : "Student added to the workspace.");
    } catch (error) {
      errorBox.textContent = error.message;
    }
  });
  $("#studentTableBody").addEventListener("click", async event => {
    const edit = event.target.closest(".edit-student");
    const remove = event.target.closest(".delete-student");
    if (edit) {
      const student = studentsCache.find(item => item.id === Number(edit.dataset.id));
      if (student) openStudentModal(student);
    }
    if (remove && window.confirm("Delete this student record? This cannot be undone.")) {
      try {
        await api(`/api/students/${remove.dataset.id}`, { method: "DELETE" });
        await loadStudents();
        showToast("Student record deleted.");
      } catch (error) { showToast(error.message, "error"); }
    }
  });
  loadStudents().catch(error => showToast(error.message, "error"));
}

function renderPerformanceResult(result) {
  const box = $("#performanceResult");
  const passColor = result.pass_probability >= 70 ? "good" : "warn";
  box.innerHTML = `<div class="result-content"><div class="result-topline"><span class="eyebrow">MODEL ESTIMATE</span><span class="risk-badge risk-${result.risk.toLowerCase()}">${escapeHTML(result.risk)} screening risk</span></div>
    <div class="score-block"><span>Expected marks</span><strong>${result.expected_marks}<small> / 100</small></strong><span class="performance-category">${escapeHTML(result.category)} performance</span></div>
    <div class="probability-row"><span>Estimated pass probability</span><strong class="${passColor}">${result.pass_probability}%</strong></div><div class="probability-track"><i style="width:${result.pass_probability}%"></i></div>
    <div class="probability-row"><span>Estimated fail probability</span><strong class="fail-color">${result.fail_probability}%</strong></div>
    <div class="recommendation-callout"><span>✦</span><div><strong>Suggested next step</strong><p>${result.expected_marks < 50 ? "Arrange subject support and make a short, achievable study plan." : "Review progress with the student and maintain consistent academic check-ins."}</p></div></div>
    <p class="model-disclaimer">${escapeHTML(result.model_note)}</p></div>`;
}

function renderDropoutResult(result) {
  const box = $("#dropoutResult");
  const className = result.risk.toLowerCase();
  box.innerHTML = `<div class="result-content"><div class="result-topline"><span class="eyebrow">SCREENING ESTIMATE</span><span class="risk-badge risk-${className}">${escapeHTML(result.risk)} risk</span></div>
    <div class="risk-score-wrap"><div class="risk-gauge gauge-${className}"><strong>${result.probability}<small>%</small></strong></div><div><span class="score-label">Estimated probability</span><h2>${escapeHTML(result.risk)} screening level</h2><p>Consider this estimate alongside the student’s own perspective.</p></div></div>
    <div class="result-section"><h3>Contributing indicators</h3><ul class="factor-list">${result.contributing_factors.map(item => `<li>${escapeHTML(item)}</li>`).join("")}</ul></div>
    <div class="result-section"><h3>Supportive next steps</h3><ul class="recommendation-list">${result.recommendations.map(item => `<li>${escapeHTML(item)}</li>`).join("")}</ul></div>
    <p class="model-disclaimer">${escapeHTML(result.model_note)}</p></div>`;
}

function setupPrediction(formId, endpoint, errorId, render) {
  const form = document.getElementById(formId);
  if (!form) return;
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const errorBox = document.getElementById(errorId);
    errorBox.textContent = "";
    const button = $("button[type='submit']", form);
    button.disabled = true;
    button.classList.add("is-loading");
    try {
      const result = await api(endpoint, { method: "POST", body: JSON.stringify(formValues(form)) });
      render(result);
    } catch (error) {
      errorBox.textContent = error.message;
    } finally {
      button.disabled = false;
      button.classList.remove("is-loading");
    }
  });
}

async function loadAnalytics() {
  const rows = await api("/api/analytics");
  const colors = ["#4781e8", "#42bad0", "#a18af5", "#41b88a", "#f1ae4c", "#e7778a"];
  const labels = rows.map(row => row.student_id);
  makeChart("analyticsPerformance", {
    type: "bar",
    data: { labels, datasets: [{ label: "Predicted marks", data: rows.map(row => row.expected_marks), backgroundColor: rows.map((_, i) => colors[i % colors.length]), borderRadius: 5, maxBarThickness: 30 }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: {
      x: { grid: { display: false }, ticks: { color: "#7c8799" }, border: { display: false } },
      y: { min: 0, max: 100, ticks: { color: "#8c97a8", stepSize: 20 }, grid: { color: "#edf0f5" }, border: { display: false } }
    } }
  });
  makeChart("attendanceChart", {
    type: "bar",
    data: { labels, datasets: [{ label: "Attendance %", data: rows.map(row => row.attendance), backgroundColor: rows.map(row => row.attendance < 75 ? "#f0ad4e" : "#47bfa3"), borderRadius: 5, maxBarThickness: 30 }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: {
      x: { grid: { display: false }, ticks: { color: "#7c8799" }, border: { display: false } },
      y: { min: 0, max: 100, ticks: { color: "#8c97a8", stepSize: 20 }, grid: { color: "#edf0f5" }, border: { display: false } }
    } }
  });
  const levels = ["Low", "Medium", "High"];
  const counts = levels.map(level => rows.filter(row => row.risk === level).length);
  makeChart("analyticsRisk", {
    type: "bar",
    data: { labels: levels, datasets: [{ label: "Students", data: counts, backgroundColor: ["#39b98b", "#f0ac48", "#ed7180"], borderRadius: 7, maxBarThickness: 90 }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: {
      x: { grid: { display: false }, ticks: { color: "#566378", font: { size: 14, weight: 600 } }, border: { display: false } },
      y: { beginAtZero: true, ticks: { precision: 0, color: "#8c97a8" }, grid: { color: "#edf0f5" }, border: { display: false } }
    } }
  });
  const table = $("#analyticsTableBody");
  table.innerHTML = rows.map(row => `<tr><td><div class="table-person"><span class="person-initial">${escapeHTML(row.name.slice(0, 1))}</span><span class="person-info"><strong>${escapeHTML(row.name)}</strong><small>${escapeHTML(row.student_id)}</small></span></div></td><td>${row.attendance}%</td><td><strong>${row.expected_marks}</strong> / 100</td><td><span class="risk-badge risk-${row.risk.toLowerCase()}">${row.risk}</span></td><td>${row.risk_probability}%</td></tr>`).join("");
}

function setupLogin() {
  const form = $("#loginForm");
  if (!form) return;
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const error = $("#loginError");
    error.textContent = "";
    const button = $("button[type='submit']", form);
    button.disabled = true;
    try {
      const result = await api("/login", { method: "POST", body: JSON.stringify({
        email: form.elements.email.value, password: form.elements.password.value
      }) });
      window.location.href = result.redirect;
    } catch (err) {
      error.textContent = err.message;
      button.disabled = false;
    }
  });
}

function setupMobileMenu() {
  const toggle = $("#menuToggle");
  if (!toggle) return;
  toggle.addEventListener("click", () => $("#sidebar").classList.toggle("sidebar-open"));
  document.addEventListener("click", event => {
    const sidebar = $("#sidebar");
    if (sidebar?.classList.contains("sidebar-open") && !sidebar.contains(event.target) && event.target !== toggle) {
      sidebar.classList.remove("sidebar-open");
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setupLogin();
  setupMobileMenu();
  const page = document.body.dataset.page;
  if (page === "dashboard") loadDashboard().catch(error => showToast(error.message, "error"));
  if (page === "students") setupStudents();
  if (page === "performance") setupPrediction("performanceForm", "/api/predict/performance", "performanceFormError", renderPerformanceResult);
  if (page === "dropout") setupPrediction("dropoutForm", "/api/predict/dropout", "dropoutFormError", renderDropoutResult);
  if (page === "analytics") loadAnalytics().catch(error => showToast(error.message, "error"));
});
