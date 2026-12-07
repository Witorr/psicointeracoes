import "../../shared/sidebar.js";
import { apiJson, jsonBody, safeErrorMessage } from "../../shared/api.js";
import { clinicalState, initializeProfessionalWorkspace, ROLE_CONFIG } from "./data.js";
import { toast } from "./toast.js";

const pageWorkspace = document.querySelector("main.workspace");
const isCurrentPage = () => pageWorkspace?.isConnected && document.body.dataset.page === "medications";
if (isCurrentPage()) {
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const canPrescribe = () => {
  if (ROLE_CONFIG[clinicalState.activeRole]?.canPrescribe) return true;
  if (clinicalState.activeRole === "especialista") return clinicalState.profissaoOrigem === "medico" && clinicalState.habilitacoes.includes("prescricao_habilitada");
  return ["farmaceutico", "enfermeiro"].includes(clinicalState.activeRole) && clinicalState.habilitacoes.includes("prescricao_protocolo");
};

function render() {
  if (!isCurrentPage()) return;
  const query = (document.getElementById("med-search").value || "").trim().toLocaleLowerCase("pt-BR");
  const filtered = clinicalState.medications.filter((item) => [item.principio_ativo, item.nome_comercial, item.codigo_atc].some((value) => String(value || "").toLocaleLowerCase("pt-BR").includes(query)));
  document.getElementById("table-meds").innerHTML = filtered.map((item) => `<tr><td>${escapeHtml(item.principio_ativo)}</td><td>${escapeHtml(item.nome_comercial || "—")}</td><td><code>${escapeHtml(item.codigo_atc)}</code></td><td>${escapeHtml(item.concentracao)}</td><td class="muted">${escapeHtml(item.fonte_validacao || "—")}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">Nenhum medicamento cadastrado no catálogo.</td></tr>';
  const patient = clinicalState.patients.find((item) => item.id === clinicalState.activePatientId);
  document.getElementById("trat-pac-label").textContent = patient?.nome || "Nenhum paciente selecionado";
  document.getElementById("trat-med-select").innerHTML = clinicalState.medications.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.principio_ativo)} (${escapeHtml(item.concentracao)})</option>`).join("");
  const treatments = clinicalState.treatments.filter((item) => item.paciente_id === clinicalState.activePatientId);
  document.getElementById("treatments-list").innerHTML = treatments.map((item) => `<article class="item-card"><div class="item-card-head"><strong>${escapeHtml(item.principio_ativo)} · ${escapeHtml(item.dose)}</strong><span class="tag ${item.status === "ativo" ? "ok" : "warn"}">${escapeHtml(item.status)}</span></div><div class="muted treatment-detail">${escapeHtml(item.frequencia)}</div><div class="muted">Início: ${escapeHtml(item.data_inicio || "—")}</div></article>`).join("") || '<p class="muted">Nenhum tratamento registrado para este paciente.</p>';
  document.getElementById("prescribe-badge").textContent = canPrescribe() ? "Prescrição autorizada pelo perfil" : "Prescrição não autorizada para este perfil";
  document.getElementById("btn-prescribe").disabled = !canPrescribe() || !clinicalState.activePatientId || !clinicalState.medications.length;
  document.getElementById("form-med").querySelector("button[type=submit]").disabled = !clinicalState.activePatientId;
}

document.getElementById("med-search").addEventListener("input", render);
document.getElementById("form-med").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form).entries());
  const atc = String(data.codigo_atc || "").trim().toUpperCase();
  if (!atc.startsWith("N05") && !atc.startsWith("N06") && !atc.startsWith("N03A")) {
    toast("Informe um código ATC iniciado por N05, N06 ou N03A.");
    return;
  }
  data.codigo_atc = atc;
  try {
    await apiJson("/medications", { method: "POST", body: jsonBody(data) });
    await initializeProfessionalWorkspace(clinicalState.activePatientId);
    toast("Medicamento cadastrado no catálogo."); form.reset(); render();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível cadastrar o medicamento.")); }
});

document.getElementById("form-treatment").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!canPrescribe()) { toast("Ação bloqueada pelo perfil profissional e pelas habilitações registradas."); return; }
  if (!clinicalState.activePatientId) { toast("Selecione um paciente vinculado."); return; }
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form).entries());
  try {
    await apiJson("/treatments", { method: "POST", body: jsonBody({ ...data, paciente_id: clinicalState.activePatientId, data_inicio: new Date().toISOString().slice(0, 10) }) });
    await initializeProfessionalWorkspace(clinicalState.activePatientId);
    toast("Tratamento salvo com histórico."); form.reset(); render();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível registrar o tratamento.")); }
});

render();
}
