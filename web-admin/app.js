import "../shared/sidebar.js";
import { apiJson, jsonBody, safeErrorMessage } from "../shared/api.js";
import { icon } from "../shared/icons.js";

const state = { indicators: {}, patients: [], professionals: [], links: [], requests: [], questionnaires: [], alertRules: [], ownRoles: [] };
document.getElementById("control-create-slot").append(document.querySelector("#view-professionals .split > .panel"));
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const toast = (message) => {
  const element = document.getElementById("toast");
  element.textContent = message;
  element.classList.add("show");
  setTimeout(() => element.classList.remove("show"), 3200);
};
const items = (path, key = "items") => apiJson(path).then((data) => data[key] || []);
const formValues = (form) => Object.fromEntries(new FormData(form).entries());

async function loadAll() {
  const [indicators, patients, professionals, links, requests, questionnaires, alertRules, self] = await Promise.all([
    apiJson("/administration/indicators"), items("/patients"), items("/professionals"),
    items("/access-management/links"), items("/access-management/requests"), items("/questionnaires"),
    items("/alerts/rules"), apiJson("/auth/me")
  ]);
  state.indicators = indicators.indicadores || {};
  Object.assign(state, { patients, professionals, links, requests, questionnaires, alertRules });
  state.ownRoles = self.roles || [];
  renderAll();
}

function renderAll() {
  document.getElementById("control-current-roles").innerHTML = state.ownRoles.map((role) => `<span class="control-role">${escapeHtml(role)}</span>`).join("");
  updateSelfFields();
  const kpis = [
    ["Pacientes ativos", state.indicators.pacientes_ativos || 0, "patients"],
    ["Profissionais ativos", state.indicators.profissionais_ativos || 0, "professionals"],
    ["Vínculos ativos", state.indicators.vinculos_ativos || 0, "links"],
    ["Solicitações pendentes", state.indicators.solicitacoes_pendentes || 0, "forms"],
    ["Questionários publicados", state.indicators.questionarios_publicados || 0, "audit"],
    ["Eventos auditados", state.indicators.eventos_auditoria || 0, "alerts"]
  ];
  document.getElementById("kpi-grid").innerHTML = kpis.map(([label, value, symbol], index) => {
    return `<article class="kpi-card${index === 5 ? " kpi-card-featured" : ""}"><div class="kpi-card-top"><span class="kpi-icon" aria-hidden="true">${icon(symbol)}</span></div><div class="kpi-card-value">${value}</div><div class="kpi-card-label">${label}</div></article>`;
  }).join("");
  const pending = state.requests.filter((request) => request.status === "pendente");
  document.getElementById("dashboard-requests").innerHTML = pending.map((request) => `<article class="request-card"><div><strong>${escapeHtml(request.id)}</strong> · Paciente <code>${escapeHtml(request.paciente_id)}</code> ↔ Profissional <code>${escapeHtml(request.profissional_id)}</code><p>${escapeHtml(request.justificativa)}</p></div><div class="row-actions">${request.origem === "profissional" ? '<span class="muted">Aguardando confirmação do paciente</span>' : `<button class="btn-sm" data-decision="aprovada" data-id="${escapeHtml(request.id)}">Aprovar</button>`}<button class="btn-sm danger" data-decision="rejeitada" data-id="${escapeHtml(request.id)}">Rejeitar</button></div></article>`).join("") || '<p class="muted">Nenhuma solicitação de vínculo pendente.</p>';
  document.getElementById("table-patients").innerHTML = state.patients.map((patient) => `<tr><td><code>${escapeHtml(patient.id)}</code></td><td>${escapeHtml(patient.nome_mascarado)}</td><td>${escapeHtml(patient.cpf_mascarado)}</td><td>${escapeHtml(patient.email_mascarado)}</td><td>${patient.ativo ? "Ativo" : "Inativo"}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">Nenhum paciente cadastrado.</td></tr>';
  document.getElementById("table-professionals").innerHTML = state.professionals.map((professional) => {
    const next = professional.situacao_cadastral === "ativo" ? "suspenso" : "ativo";
    return `<tr><td>${escapeHtml(professional.nome)}</td><td>${escapeHtml(professional.categoria_profissional)} / ${escapeHtml(professional.profissao_origem)}</td><td>${escapeHtml(professional.especialidade || "—")}</td><td>${escapeHtml(professional.registro_profissional)}/${escapeHtml(professional.uf_registro)}</td><td>${escapeHtml(professional.situacao_cadastral)}</td><td><button class="btn-sm" data-status="${next}" data-id="${escapeHtml(professional.id)}">${next === "ativo" ? "Ativar" : "Suspender"}</button></td></tr>`;
  }).join("") || '<tr><td colspan="6" class="muted">Nenhum profissional cadastrado.</td></tr>';
  document.getElementById("link-paciente").innerHTML = state.patients.map((patient) => `<option value="${escapeHtml(patient.id)}">${escapeHtml(patient.nome_mascarado)} · ${escapeHtml(patient.id)}</option>`).join("");
  document.getElementById("link-profissional").innerHTML = state.professionals.map((professional) => `<option value="${escapeHtml(professional.id)}">${escapeHtml(professional.nome)} · ${escapeHtml(professional.id)}</option>`).join("");
  document.getElementById("table-links").innerHTML = state.links.map((link) => `<tr><td><code>${escapeHtml(link.id)}</code></td><td>${escapeHtml(link.paciente_id)}</td><td>${escapeHtml(link.profissional_id)}</td><td>${escapeHtml(link.status)}</td><td>${link.status === "ativo" ? `<button class="btn-sm danger" data-revoke="${escapeHtml(link.id)}">Revogar</button>` : "Histórico preservado"}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">Nenhum vínculo cadastrado.</td></tr>';
  document.getElementById("table-questionnaires").innerHTML = state.questionnaires.map((questionnaire) => {
    const action = questionnaire.status === "rascunho"
      ? `<button class="btn-sm" data-publish="${escapeHtml(questionnaire.versao_id || questionnaire.id)}">Validar &amp; Publicar</button>`
      : "Em produção";
    const releaseStatus = questionnaire.status === "publicada" ? "Liberado" : "Aguardando liberação";
    return `<tr><td><code>${escapeHtml(questionnaire.codigo)}</code></td><td>${escapeHtml(questionnaire.titulo)}</td><td>v${escapeHtml(questionnaire.versao)}</td><td>${escapeHtml(questionnaire.status)}</td><td>${releaseStatus}</td><td>${action}</td></tr>`;
  }).join("") || '<tr><td colspan="6" class="muted">Nenhum questionário registrado.</td></tr>';
  document.getElementById("table-alert-rules").innerHTML = state.alertRules.map((rule) => `<tr><td><code>${escapeHtml(rule.codigo)}</code></td><td>${escapeHtml(rule.categoria)}</td><td>${escapeHtml(rule.gravidade)}</td><td>${escapeHtml(rule.descricao || rule.criterio_json?.descricao || "—")}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">Nenhuma regra de alerta cadastrada.</td></tr>';
}

document.getElementById("dashboard-requests").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-decision]");
  if (!button) return;
  await action(async () => {
    await apiJson(`/access-management/requests/${encodeURIComponent(button.dataset.id)}/decision`, { method: "POST", body: jsonBody({ decisao: button.dataset.decision, motivo_decisao: "Decisão administrativa" }) });
    toast("Solicitação atualizada."); await loadAll();
  });
});

async function action(callback) {
  try { await callback(); }
  catch (error) { toast(safeErrorMessage(error, "Não foi possível concluir a operação.")); }
}

document.getElementById("table-professionals").addEventListener("click", (event) => {
  const button = event.target.closest("[data-status]"); if (!button) return;
  action(async () => { await apiJson(`/professionals/${encodeURIComponent(button.dataset.id)}/status`, { method: "PATCH", body: jsonBody({ situacao_cadastral: button.dataset.status }) }); toast("Situação profissional atualizada."); await loadAll(); });
});
document.getElementById("table-links").addEventListener("click", (event) => {
  const button = event.target.closest("[data-revoke]"); if (!button) return;
  action(async () => { await apiJson(`/access-management/links/${encodeURIComponent(button.dataset.revoke)}/revoke`, { method: "POST", body: jsonBody({ motivo_encerramento: "Encerramento administrativo" }) }); toast("Vínculo encerrado; histórico preservado."); await loadAll(); });
});
document.getElementById("table-questionnaires").addEventListener("click", (event) => {
  const button = event.target.closest("[data-publish]"); if (!button) return;
  action(async () => { await apiJson(`/questionnaires/${encodeURIComponent(button.dataset.publish)}/publish`, { method: "POST" }); toast("Versão publicada."); await loadAll(); });
});

const accountForm = document.getElementById("form-account");
const accountRole = document.getElementById("account-role");
const professionalCategory = accountForm.querySelector('[name="categoria_profissional"]');
const specialtyInput = accountForm.querySelector('[name="especialidade"]');

function updateAccountFields() {
  const role = accountRole.value;
  const patientFields = document.getElementById("patient-fields");
  const professionalFields = document.getElementById("professional-fields");
  const adminFields = document.getElementById("admin-fields");
  for (const [group, active] of [[patientFields, role === "paciente"], [professionalFields, role === "profissional"]]) {
    group.hidden = !active;
    group.querySelectorAll("input, select").forEach((field) => { field.disabled = !active; });
  }
  adminFields.hidden = role !== "administrador";
  patientFields.querySelector('[name="cpf"]').required = role === "paciente";
  patientFields.querySelector('[name="data_nascimento"]').required = role === "paciente";
  professionalFields.querySelector('[name="categoria_profissional"]').required = role === "profissional";
  professionalFields.querySelector('[name="profissao_origem"]').required = role === "profissional";
  professionalFields.querySelector('[name="registro_profissional"]').required = role === "profissional";
  professionalFields.querySelector('[name="uf_registro"]').required = role === "profissional";
  specialtyInput.required = role === "profissional" && professionalCategory.value === "especialista";
}

accountRole.addEventListener("change", updateAccountFields);
professionalCategory.addEventListener("change", updateAccountFields);
updateAccountFields();

accountForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  action(async () => {
    const payload = formValues(form);
    if (payload.role === "paciente") payload.cpf = payload.cpf.replace(/\D/g, "");
    const result = await apiJson("/users/provision", { method: "POST", body: jsonBody(payload) });
    toast(result.invitation_sent
      ? `Perfil criado. Convite enviado para ${payload.email}.`
      : `Perfil criado e vinculado à conta existente (${payload.email}).`);
    form.reset();
    updateAccountFields();
    await loadAll();
  });
});
const selfForm = document.getElementById("form-self-profile");
const selfRole = document.getElementById("self-role");
function updateSelfFields() {
  const isPatient = selfRole.value === "paciente";
  for (const [group, active] of [[document.getElementById("self-patient-fields"), isPatient], [document.getElementById("self-professional-fields"), !isPatient]]) {
    group.hidden = !active;
    group.querySelectorAll("input, select").forEach((field) => { field.disabled = !active; field.required = active && field.name !== "especialidade"; });
  }
  const specialty = selfForm.querySelector('[name="especialidade"]');
  specialty.required = !isPatient && selfForm.querySelector('[name="categoria_profissional"]').value === "especialista";
  selfForm.querySelector('button[type="submit"]').disabled = state.ownRoles.includes(selfRole.value);
}
selfRole.addEventListener("change", updateSelfFields);
selfForm.querySelector('[name="categoria_profissional"]').addEventListener("change", updateSelfFields);
updateSelfFields();
selfForm.addEventListener("submit", (event) => {
  event.preventDefault();
  action(async () => {
    const payload = formValues(selfForm);
    if (payload.role === "paciente") payload.cpf = payload.cpf.replace(/\D/g, "");
    await apiJson("/users/me/profiles", { method: "POST", body: jsonBody(payload) });
    toast("Perfil vinculado à sua conta.");
    selfForm.reset();
    await loadAll();
    updateSelfFields();
  });
});
document.getElementById("form-link").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  action(async () => { await apiJson("/access-management/links", { method: "POST", body: jsonBody(formValues(form)) }); toast("Vínculo ativo criado."); form.reset(); await loadAll(); });
});
document.getElementById("form-questionnaire").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  action(async () => {
    const created = await apiJson("/questionnaires", { method: "POST", body: jsonBody(formValues(form)) });
    toast(created.already_draft ? "Já existe um rascunho com este código." : `Versão v${created.versao} registrada como rascunho.`);
    form.reset();
    await loadAll();
  });
});
document.getElementById("form-alert-rule").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  action(async () => { await apiJson("/alerts/rules", { method: "POST", body: jsonBody(formValues(form)) }); toast("Regra registrada no banco."); form.reset(); await loadAll(); });
});

loadAll().catch((error) => { toast(safeErrorMessage(error, "Não foi possível carregar os dados agora.")); });
