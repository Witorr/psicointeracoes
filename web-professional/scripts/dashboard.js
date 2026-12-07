import { icon } from "../../shared/icons.js";
import "../../shared/sidebar.js";
import { clinicalState } from "./data.js";

const pageWorkspace = document.querySelector("main.workspace");
if (pageWorkspace?.isConnected && document.body.dataset.page === "dashboard") {
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  const patient = clinicalState.patients.find((item) => item.id === clinicalState.activePatientId);
  const patientTreatments = clinicalState.treatments.filter((item) => item.paciente_id === clinicalState.activePatientId && item.status === "ativo");
  const patientAlerts = clinicalState.alerts.filter((item) => item.paciente_id === clinicalState.activePatientId && item.status !== "tratado");
  const metrics = [
    { value: clinicalState.patients.length, label: "Pacientes vinculados", icon: "patients" },
    { value: patientTreatments.length, label: "Tratamentos ativos", icon: "treatments" },
    { value: patientAlerts.length, label: "Alertas em aberto", icon: "alerts" },
    { value: clinicalState.medications.length, label: "Psicotrópicos no catálogo", icon: "medications" }
  ];

  pageWorkspace.querySelector("#kpi-grid").innerHTML = metrics.map((metric) => `<article class="kpi-card"><div class="kpi-card-top"><span>${metric.label}</span><span class="kpi-icon">${icon(metric.icon)}</span></div><b>${metric.value}</b></article>`).join("");
  pageWorkspace.querySelector("#dash-alerts").innerHTML = patientAlerts.map((alert) => `<article class="item-card"><div class="dashboard-alert-head"><strong>${escapeHtml(alert.categoria)}</strong><span class="tag ${alert.gravidade === "alta" || alert.gravidade === "critica" ? "danger" : "warn"}">${escapeHtml(alert.status)}</span></div><p>${escapeHtml(alert.descricao)}</p></article>`).join("") || '<p class="muted">Não há alertas clínicos abertos para este paciente.</p>';

  const chartHeading = pageWorkspace.querySelector(".dashboard-chart-panel .panel-head .muted");
  chartHeading.textContent = patient ? `Comparação temporal — ${patient.nome}` : "Sem paciente vinculado";
  const points = clinicalState.assessmentScores;
  const target = pageWorkspace.querySelector("#dash-chart");
  if (!points.length) {
    target.innerHTML = '<p class="chart-empty-state">As avaliações registradas aparecerão aqui.</p>';
  } else {
    const width = 760;
    const height = 330;
    const padX = 72;
    const padY = 44;
    const max = Math.max(27, ...points.map((item) => item.value));
    const coords = points.map((point, index) => ({
      ...point,
      x: points.length === 1 ? width / 2 : padX + index * ((width - padX * 2) / (points.length - 1)),
      y: height - padY - (point.value / max) * (height - padY * 2)
    }));
    const grid = [0, Math.round(max / 2), max].map((value) => {
      const y = height - padY - (value / max) * (height - padY * 2);
      return `<line x1="${padX}" y1="${y}" x2="${width - padX}" y2="${y}" class="chart-grid"/><text x="${padX - 12}" y="${y + 4}" text-anchor="end" class="chart-axis-label">${value}</text>`;
    }).join("");
    const path = coords.map((point) => `${point.x},${point.y}`).join(" ");
    target.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Evolução real das avaliações PHQ-9 registradas">${grid}${coords.length > 1 ? `<polyline class="chart-line" points="${path}"/>` : ""}${coords.map((point) => `<g><circle class="chart-point" cx="${point.x}" cy="${point.y}" r="7"/><text x="${point.x}" y="${point.y - 17}" text-anchor="middle" class="chart-value">${escapeHtml(point.value)}</text><text x="${point.x}" y="${height - 8}" text-anchor="middle" class="chart-axis-label">${escapeHtml(new Date(point.label).toLocaleDateString("pt-BR"))}</text></g>`).join("")}</svg>`;
  }
}
