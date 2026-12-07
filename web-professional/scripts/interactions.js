import "../../shared/sidebar.js";
import { apiJson, jsonBody, safeErrorMessage } from "../../shared/api.js";
import { clinicalState } from "./data.js";
import { toast } from "./toast.js";

const pageWorkspace = document.querySelector("main.workspace");
const isCurrentPage = () => pageWorkspace?.isConnected && document.body.dataset.page === "interactions";
if (isCurrentPage()) {
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
document.getElementById("interaction-checkboxes").innerHTML = clinicalState.medications.map((medication) => `<label class="check-item"><input type="checkbox" class="int-check" value="${escapeHtml(medication.principio_ativo)}"><span><strong>${escapeHtml(medication.principio_ativo)}</strong> (${escapeHtml(medication.nome_comercial || "Genérico")}) · <code>${escapeHtml(medication.codigo_atc)}</code></span></label>`).join("") || '<p class="muted">O catálogo de medicamentos não possui registros.</p>';

document.getElementById("btn-run-interactions").addEventListener("click", async () => {
  const selected = Array.from(document.querySelectorAll(".int-check:checked"), (checkbox) => checkbox.value);
  const container = document.getElementById("interaction-results");
  if (selected.length < 2) { container.innerHTML = '<p class="muted">Selecione ao menos dois psicotrópicos para iniciar a análise.</p>'; return; }
  if (!clinicalState.activePatientId) { toast("Selecione um paciente vinculado para registrar a consulta."); return; }
  try {
    const response = await apiJson("/interactions/check", { method: "POST", body: jsonBody({ paciente_id: clinicalState.activePatientId, principios_ativos: selected }) });
    if (!isCurrentPage()) return;
    const results = response.resultados.length ? response.resultados.map((item) => `<article class="item-card"><div class="item-card-head"><strong>${escapeHtml(item.principio_a).toUpperCase()} + ${escapeHtml(item.principio_b).toUpperCase()}</strong><span class="tag ${item.gravidade === "grave" || item.gravidade === "contraindicada" ? "danger" : "warn"}">${escapeHtml(item.gravidade).toUpperCase()} · ${escapeHtml(item.tipo)}</span></div><p class="interaction-copy"><strong>Risco:</strong> ${escapeHtml(item.risco)}</p><p class="interaction-copy"><strong>Monitoramento:</strong> ${escapeHtml(item.conduta || "Consulte a fonte de referência.")}</p><div class="muted">Fonte: ${escapeHtml(item.fonte)}</div></article>`).join("") : `<article class="item-card"><strong>Nenhuma interação encontrada na base consultada</strong><p class="muted interaction-copy">Medicamentos analisados: ${escapeHtml(selected.join(", "))}</p></article>`;
    container.innerHTML = `${results}<div class="disclaimer-box"><strong>Aviso clínico:</strong> ${escapeHtml(response.aviso_clinico)}</div>`;
  } catch (error) { toast(safeErrorMessage(error, "Não foi possível consultar a base de interações.")); }
});
}
