import { apiJson, jsonBody, safeErrorMessage } from "../../shared/api.js";
import "../../shared/sidebar.js";
import { clinicalState, initializeProfessionalWorkspace, persistState } from "./data.js";
import { toast } from "./toast.js";

const pageWorkspace = document.querySelector("main.workspace");
const isCurrentPage = () => pageWorkspace?.isConnected && document.body.dataset.page === "patients";
if (isCurrentPage()) {
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
function renderPatients() {
  if (!isCurrentPage()) return;
  document.getElementById("table-linked-patients").innerHTML = clinicalState.patients.map((patient) => {
    const treatments = clinicalState.treatments.filter((item) => item.paciente_id === patient.id).map((item) => `${item.principio_ativo} ${item.dose}`).join(", ") || "Sem tratamento registrado";
    return `<tr><td>${escapeHtml(patient.nome)}</td><td>${escapeHtml(treatments)}</td><td>${escapeHtml(patient.ultima_avaliacao || "Sem avaliação registrada")}</td><td><button class="btn-sm select-patient" type="button" data-patient-id="${escapeHtml(patient.id)}">Selecionar</button></td></tr>`;
  }).join("") || '<tr><td colspan="4" class="muted">Nenhum paciente possui vínculo ativo com este profissional.</td></tr>';
}

document.getElementById("table-linked-patients").addEventListener("click", async (event) => {
  const button = event.target.closest(".select-patient");
  if (!button || !isCurrentPage()) return;
  try {
    await initializeProfessionalWorkspace(button.dataset.patientId);
    if (!isCurrentPage()) return;
    persistState();
    const patient = clinicalState.patients.find((item) => item.id === clinicalState.activePatientId);
    document.getElementById("active-patient-pill").textContent = `Paciente selecionado: ${patient.nome}`;
    toast("Paciente selecionado.");
    renderPatients();
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível selecionar o paciente.")); }
});

renderPatients();

async function loadLinkRequests() {
  const result = await apiJson("/patients/professional-link-requests");
  if (!isCurrentPage()) return;
  document.getElementById("professional-link-requests").innerHTML = (result.items || []).map((item) =>
    `<div class="patient-request-row"><span>Pedido ${escapeHtml(String(item.id).slice(0, 8))}</span><span class="tag ${item.status === "aprovada" ? "ok" : "warn"}">${item.status === "aprovada" ? "Vínculo ativo" : item.status === "pendente" ? "Aguardando paciente" : "Recusado"}</span></div>`
  ).join("") || '<p class="muted">Nenhuma solicitação enviada.</p>';
}

for (const [formId, path, success] of [
  ["form-invite-patient", "/patients/professional-invitations", "Convite enviado. O vínculo aguarda a confirmação do paciente."],
  ["form-request-patient-link", "/patients/professional-link-requests", "Pedido enviado. O paciente poderá confirmar o vínculo no perfil."],
]) {
  const form = document.getElementById(formId);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    const payload = Object.fromEntries(new FormData(form));
    if (payload.cpf) payload.cpf = payload.cpf.replace(/\D/g, "");
    try {
      const result = await apiJson(path, { method: "POST", body: jsonBody(payload) });
      if (!isCurrentPage()) return;
      toast(result.message || (result.invitation_sent === false ? "Perfil criado para conta existente. O paciente pode confirmar o vínculo ao entrar." : success));
      form.reset();
      await loadLinkRequests();
    } catch (error) { toast(safeErrorMessage(error)); }
    finally { button.disabled = false; }
  });
}

loadLinkRequests().catch((error) => toast(safeErrorMessage(error, "Não foi possível carregar as solicitações.")));
}
