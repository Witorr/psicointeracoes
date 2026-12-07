import "../../shared/sidebar.js";
import { apiJson, jsonBody, safeErrorMessage } from "../../shared/api.js";
import { clinicalState, initializeProfessionalWorkspace } from "./data.js";
import { toast } from "./toast.js";

const pageWorkspace = document.querySelector("main.workspace");
const isCurrentPage = () => pageWorkspace?.isConnected && document.body.dataset.page === "alerts";
if (isCurrentPage()) {
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
function renderAlerts() {
  if (!isCurrentPage()) return;
  document.getElementById("alerts-full-list").innerHTML = clinicalState.alerts.map((alert) => `<article class="item-card"><div class="item-card-head"><strong>${escapeHtml(alert.categoria)}</strong><span class="tag ${alert.status === "tratado" ? "ok" : "warn"}">${escapeHtml(alert.status)}</span></div><p class="alert-description">${escapeHtml(alert.descricao)}</p>${alert.status !== "tratado" ? `<div class="alert-actions"><button class="btn-sm" type="button" data-alert-id="${escapeHtml(alert.id)}" data-status="visualizado">Marcar visualizado</button><button class="btn-sm" type="button" data-alert-id="${escapeHtml(alert.id)}" data-status="tratado">Concluir tratativa</button></div>` : `<div class="muted">Tratativa: ${escapeHtml(alert.justificativa_tratativa || "Registrada")}</div>`}</article>`).join("") || '<p class="muted">Não há alertas para pacientes vinculados.</p>';
  document.getElementById("schedules-list").innerHTML = clinicalState.schedules.map((schedule) => `<article class="item-card"><strong>${escapeHtml(schedule.questionario)}</strong> · A cada <strong>${escapeHtml(schedule.frequencia_dias)} dias</strong> (início: ${escapeHtml(schedule.data_inicio)})<div class="muted">${escapeHtml(schedule.justificativa)}</div></article>`).join("") || '<p class="muted">Nenhuma programação individual cadastrada.</p>';
}

document.getElementById("alerts-full-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-alert-id]");
  if (!button || !isCurrentPage()) return;
  try {
    await apiJson(`/alerts/${encodeURIComponent(button.dataset.alertId)}/transition`, { method: "POST", body: jsonBody({ novo_status: button.dataset.status, justificativa_tratativa: button.dataset.status === "tratado" ? "Avaliado pelo profissional responsável." : "" }) });
    if (!isCurrentPage()) return;
    await initializeProfessionalWorkspace(clinicalState.activePatientId);
    toast("Alerta atualizado."); renderAlerts();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível atualizar o alerta.")); }
});

const questionnaireSelect = document.querySelector('#form-schedule select[name="questionario"]');
if (questionnaireSelect) {
  questionnaireSelect.name = "versao_id";
  questionnaireSelect.innerHTML = clinicalState.questionnaires.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.codigo)} · ${escapeHtml(item.titulo)}</option>`).join("");
  questionnaireSelect.disabled = !clinicalState.questionnaires.length;
}
document.getElementById("form-schedule").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!clinicalState.activePatientId) { toast("Selecione um paciente vinculado."); return; }
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form).entries());
  try {
    await apiJson("/schedules", { method: "POST", body: jsonBody({ ...data, paciente_id: clinicalState.activePatientId, frequencia_dias: Number(data.frequencia_dias) }) });
    if (!isCurrentPage()) return;
    await initializeProfessionalWorkspace(clinicalState.activePatientId);
    toast("Programação salva."); form.reset(); renderAlerts();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível salvar a programação.")); }
});

renderAlerts();
}
