import "../../shared/sidebar.js";
import { apiJson, jsonBody, safeErrorMessage } from "../../shared/api.js";
import { clinicalState, initializeProfessionalWorkspace } from "./data.js";
import { toast } from "./toast.js";

const pageWorkspace = document.querySelector("main.workspace");
const isCurrentPage = () => pageWorkspace?.isConnected && document.body.dataset.page === "history";
if (isCurrentPage()) {
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
function renderHistory() {
  if (!isCurrentPage()) return;
  document.getElementById("timeline-list").innerHTML = clinicalState.history.map((record) => `<article class="timeline-item"><time>${escapeHtml(new Date(record.ocorrido_em || record.data).toLocaleString("pt-BR"))} · ${escapeHtml(record.origem)}</time><strong>${escapeHtml(record.titulo)}</strong><p>${escapeHtml(record.detalhe)}</p></article>`).join("") || '<p class="muted">Sem registros históricos para este paciente.</p>';
}

document.getElementById("form-note").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!clinicalState.activePatientId) { toast("Selecione um paciente vinculado antes de registrar evolução."); return; }
  const formElement = event.currentTarget;
  const form = new FormData(formElement);
  const content = String(form.get("conteudo") || "").trim();
  if (!content) return;
  try {
    await apiJson(`/patient-history/${encodeURIComponent(clinicalState.activePatientId)}/notes`, { method: "POST", body: jsonBody({ conteudo: content, visivel_paciente: false }) });
    if (!isCurrentPage()) return;
    await initializeProfessionalWorkspace(clinicalState.activePatientId);
    formElement.reset();
    toast("Evolução assinada e salva no histórico.");
    renderHistory();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível salvar a evolução.")); }
});

renderHistory();
}
