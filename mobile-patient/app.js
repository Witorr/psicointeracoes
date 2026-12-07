import { apiJson, getAccessToken, jsonBody, safeErrorMessage, signIn, signOut } from "../shared/api.js";

const MOOD_OPTIONS = [
  { id: "muito_bem", label: "Muito bem", color: "#4F8A69", mouth: "M10 21c3 4 11 4 14 0" },
  { id: "bem", label: "Bem", color: "#648A79", mouth: "M11 21c2.5 2.5 9.5 2.5 12 0" },
  { id: "mais_ou_menos", label: "Mais ou menos", color: "#D9B96E", mouth: "M11 22h12" },
  { id: "nao_muito_bem", label: "Não muito bem", color: "#E9BFA8", mouth: "M11 23c2.5-2.5 9.5-2.5 12 0" },
  { id: "muito_mal", label: "Muito mal", color: "#C76A68", mouth: "M10 24c3-4 11-4 14 0" }
];

const appState = { filter: "todos", patient: null, records: [], treatments: [], notifications: [], questionnaires: [], pendingLinks: [], activeQuestionnaire: null };
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const dateLabel = (value) => value ? new Date(value).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "";

function showToast(message) {
  const element = document.getElementById("toast");
  element.textContent = message;
  element.classList.add("show");
  setTimeout(() => element.classList.remove("show"), 3000);
}

function moodSvg(mood) {
  return `<svg class="mood-face" viewBox="0 0 34 34" fill="none" aria-hidden="true"><circle cx="17" cy="17" r="15" fill="${mood.color}" fill-opacity=".28" stroke="${mood.color}" stroke-width="2"/><circle cx="12.5" cy="14" r="1.7" fill="#315B50"/><circle cx="21.5" cy="14" r="1.7" fill="#315B50"/><path d="${mood.mouth}" stroke="#315B50" stroke-width="2" stroke-linecap="round"/></svg>`;
}

async function loadPatientData() {
  const profile = await apiJson("/auth/me");
  if (!profile.roles?.includes("paciente")) throw new Error("Esta conta não está vinculada ao perfil de paciente.");
  appState.patient = await apiJson("/patients/me");
  const [history, treatments, notifications, questionnaires, linkRequests] = await Promise.all([
    apiJson(`/patient-history/${encodeURIComponent(appState.patient.id)}`),
    apiJson(`/treatments/patient/${encodeURIComponent(appState.patient.id)}`),
    apiJson("/notifications"), apiJson("/questionnaires/available"),
    apiJson("/access-management/my-professional-requests").catch((error) => {
      showToast(safeErrorMessage(error, "Não foi possível consultar os pedidos de vínculo."));
      return { items: [] };
    })
  ]);
  appState.records = history.eventos || [];
  appState.treatments = treatments.items || [];
  appState.notifications = notifications.notificacoes || [];
  appState.questionnaires = questionnaires.items || [];
  appState.pendingLinks = linkRequests.items || [];
  renderHomeAndLists();
}

function renderHomeAndLists() {
  const today = document.getElementById("today-date");
  today.textContent = new Date().toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  const firstName = appState.patient?.nome ? appState.patient.nome.trim().split(/\s+/)[0] : "";
  document.querySelector("#tab-home .home-header h1").textContent = firstName ? `Olá, ${firstName}` : "Seu acompanhamento";
  document.querySelector("#tab-profile .tab-header p").textContent = `${appState.patient?.email || "Conta individual"} · Dados sincronizados`;
  document.getElementById("home-journey-summary").textContent = `${appState.records.length} registros no histórico`;
  document.getElementById("home-last-record").textContent = appState.records[0] ? `Último registro: ${dateLabel(appState.records[0].ocorrido_em)}` : "Nenhum registro disponível ainda.";
  const badge = document.getElementById("notif-dot");
  badge.textContent = String(appState.notifications.filter((item) => item.status === "pendente").length);
  badge.hidden = !appState.notifications.some((item) => item.status === "pendente");

  const pendingSection = document.getElementById("pending-professional-links");
  pendingSection.hidden = !appState.pendingLinks.length;
  document.getElementById("pending-link-notice").hidden = !appState.pendingLinks.length;
  document.getElementById("pending-professional-links-list").innerHTML = appState.pendingLinks.map((item) =>
    `<div class="pending-link-row"><strong>${escapeHtml(item.profissional_nome)}</strong><span class="muted-txt">${escapeHtml(item.categoria_profissional || "Profissional de saúde")}</span><div class="pending-link-actions"><button type="button" class="btn-primary" data-link-id="${escapeHtml(item.id)}" data-decision="aprovada">Confirmar vínculo</button><button type="button" class="btn-outline" data-link-id="${escapeHtml(item.id)}" data-decision="rejeitada">Recusar</button></div></div>`
  ).join("");

  const journeyItems = [
    { title: "Primeiro registro", done: appState.records.length > 0 },
    { title: "Primeiro check-in emocional", done: appState.records.some((item) => item.tipo === "checkin_emocional") },
    { title: "Primeira atividade concluída", done: appState.records.some((item) => item.tipo === "resposta_questionario") },
    { title: "Continuidade do acompanhamento", done: appState.records.length >= 3 }
  ];
  document.getElementById("journey-trail").innerHTML = journeyItems.map((item, index) => `<div class="trail-step"><div class="trail-node ${item.done ? "done" : "pending"}">${item.done ? "✓" : index + 1}</div><div><strong style="font-size:14px;color:#315B50">${item.title}</strong><p class="muted-txt">${item.done ? "Etapa registrada no seu histórico." : "Esta etapa será atualizada conforme seu acompanhamento."}</p></div></div>`).join("");

  const historyItems = appState.filter === "todos" ? appState.records : appState.records.filter((item) => ({ checkin: "checkin_emocional", adaptacao: "adaptacao_medicamentosa", atividade: "resposta_questionario" })[appState.filter] === item.tipo);
  document.getElementById("history-list").innerHTML = historyItems.map((record) => `<article class="history-card"><time>${escapeHtml(dateLabel(record.ocorrido_em))}</time><strong>${escapeHtml(record.titulo)}</strong><p>${escapeHtml(record.detalhe)}</p></article>`).join("") || '<p class="muted-txt">Nenhum registro neste filtro.</p>';

  const latestQuestionnaire = appState.questionnaires[0];
  document.querySelector("#tab-home .card-soft h3").textContent = latestQuestionnaire?.questionario?.titulo || "Sem atividade programada";
  document.querySelector("#tab-home .card-soft .muted-txt").textContent = latestQuestionnaire?.questionario?.descricao || "Quando houver uma atividade disponível, ela aparecerá aqui.";
  document.getElementById("btn-start-guided").disabled = !latestQuestionnaire;

  const treatment = appState.treatments[0];
  const whiteRows = document.querySelectorAll("#tab-home .card-white .card-row");
  const treatmentCard = whiteRows[1]?.querySelector("h3");
  const treatmentMeta = whiteRows[1]?.querySelector(".muted-txt");
  if (!treatmentCard || !treatmentMeta) return;
  treatmentCard.textContent = treatment ? `${treatment.principio_ativo} · ${treatment.dose}` : "Nenhum tratamento cadastrado";
  treatmentMeta.textContent = treatment ? treatment.frequencia : "Os tratamentos ativos aparecerão aqui quando cadastrados.";
}

function switchTab(tab) {
  document.querySelectorAll(".nav-btn").forEach((button) => button.classList.toggle("active", button.dataset.tab === tab));
  document.querySelectorAll(".tab-view").forEach((view) => view.classList.toggle("active", view.id === `tab-${tab}`));
}

const modal = document.getElementById("flow-modal");
const flowBody = document.getElementById("flow-body");
const flowProgress = document.getElementById("flow-progress");
const flowStepLabel = document.getElementById("flow-step-label");
function closeFlow() { modal.classList.remove("active"); }
document.getElementById("btn-close-flow").addEventListener("click", closeFlow);
window.closeFlow = closeFlow;

window.openFlow = function (type) {
  modal.classList.add("active");
  if (type === "checkin") renderCheckinStep1();
  if (type === "guided") {
    appState.activeQuestionnaire = appState.questionnaires[0] || null;
    if (appState.activeQuestionnaire) renderGuidedStep(0, {});
    else flowBody.innerHTML = '<p class="muted-txt">Nenhum questionário publicado está disponível.</p>';
  }
  if (type === "adaptation") renderAdaptationFlow();
  if (type === "meds") renderMedsModal();
  if (type === "notifications") renderNotificationsModal();
};

function renderCheckinStep1() {
  flowProgress.style.width = "50%";
  flowStepLabel.textContent = "1 / 2";
  let selected = null;
  flowBody.innerHTML = `<div><h2 style="font:700 22px Manrope,sans-serif;color:#315B50;margin-bottom:16px;">Como você está se sentindo agora?</h2><div class="mood-grid">${MOOD_OPTIONS.map((mood) => `<button type="button" class="mood-btn" data-id="${mood.id}">${moodSvg(mood)}<span>${mood.label}</span></button>`).join("")}</div></div><button class="btn-primary" id="btn-checkin-next" disabled>Continuar</button>`;
  flowBody.querySelectorAll(".mood-btn").forEach((button) => button.addEventListener("click", () => {
    flowBody.querySelectorAll(".mood-btn").forEach((item) => item.classList.remove("selected"));
    button.classList.add("selected"); selected = MOOD_OPTIONS.find((item) => item.id === button.dataset.id);
    document.getElementById("btn-checkin-next").disabled = false;
  }));
  document.getElementById("btn-checkin-next").addEventListener("click", () => renderCheckinStep2(selected));
}

function renderCheckinStep2(mood) {
  flowProgress.style.width = "100%";
  flowStepLabel.textContent = "2 / 2";
  const tags = ["Calmo(a)", "Cansado(a)", "Ansioso(a)", "Tranquilo(a)", "Sensível", "Esperançoso(a)"];
  const chosen = new Set();
  flowBody.innerHTML = `<div class="stack-sm"><h2 style="font:700 21px Manrope,sans-serif;color:#315B50;">Quer contar um pouco mais sobre como está se sentindo?</h2><div class="tag-cloud">${tags.map((tag) => `<button type="button" class="feeling-tag">${tag}</button>`).join("")}</div><textarea class="flow-textarea" id="checkin-note" rows="4" placeholder="Escreva aqui se quiser (opcional)..."></textarea></div><button class="btn-primary" id="btn-checkin-save">Concluir registro</button>`;
  flowBody.querySelectorAll(".feeling-tag").forEach((button) => button.addEventListener("click", () => {
    button.classList.toggle("selected");
    if (chosen.has(button.textContent)) chosen.delete(button.textContent); else chosen.add(button.textContent);
  }));
  document.getElementById("btn-checkin-save").addEventListener("click", async () => {
    await submitFlow(async () => apiJson("/assessments/check-in", { method: "POST", body: jsonBody({ humor: mood.id, sentimentos: [...chosen], observacao: document.getElementById("checkin-note").value.trim() || null }) }), "Obrigado por compartilhar como você está.");
  });
}

function renderGuidedStep(index, answers) {
  const questionnaire = appState.activeQuestionnaire;
  const questions = questionnaire.perguntas || [];
  const question = questions[index];
  flowProgress.style.width = `${((index + 1) / questions.length) * 100}%`;
  flowStepLabel.textContent = `${index + 1} / ${questions.length}`;
  let selected = answers[question.id] ?? null;
  const options = question.opcoes || [];
  const isText = question.tipo_resposta === "texto_livre";
  const isMulti = question.tipo_resposta === "multipla_escolha";
  flowBody.innerHTML = `<div class="stack-sm"><h2 style="font:700 22px Manrope,sans-serif;color:#315B50;">${escapeHtml(question.enunciado)}</h2>${isText ? `<textarea id="answer-text" class="flow-textarea" rows="4">${escapeHtml(selected || "")}</textarea>` : `<div class="mood-grid">${(options.length ? options : [{ rotulo: "Sim", valor_referencia: "true" }, { rotulo: "Não", valor_referencia: "false" }]).map((option) => `<button type="button" class="mood-btn ${(Array.isArray(selected) ? selected : [selected]).includes(option.valor_referencia || option.rotulo) ? "selected" : ""}" data-value="${escapeHtml(option.valor_referencia || option.rotulo)}">${escapeHtml(option.rotulo)}</button>`).join("")}</div>`}</div><div style="display:flex;gap:10px;">${index > 0 ? '<button class="btn-outline" id="btn-g-prev" style="flex:1">Voltar</button>' : ""}<button class="btn-primary" id="btn-g-next" style="flex:2" ${selected ? "" : "disabled"}>${index === questions.length - 1 ? "Concluir" : "Avançar"}</button></div>`;
  if (!isText) flowBody.querySelectorAll(".mood-btn").forEach((button) => button.addEventListener("click", () => {
    if (isMulti) {
      const selectedValues = new Set(Array.isArray(selected) ? selected : []);
      if (selectedValues.has(button.dataset.value)) selectedValues.delete(button.dataset.value); else selectedValues.add(button.dataset.value);
      selected = [...selectedValues]; button.classList.toggle("selected");
    } else {
      flowBody.querySelectorAll(".mood-btn").forEach((item) => item.classList.remove("selected"));
      button.classList.add("selected"); selected = button.dataset.value;
    }
    document.getElementById("btn-g-next").disabled = !selected || !selected.length;
  }));
  if (isText) document.getElementById("answer-text").addEventListener("input", (event) => { selected = event.target.value.trim(); document.getElementById("btn-g-next").disabled = question.obrigatoria && !selected; });
  if (index > 0) document.getElementById("btn-g-prev").addEventListener("click", () => renderGuidedStep(index - 1, answers));
  document.getElementById("btn-g-next").addEventListener("click", async () => {
    if (isText) selected = document.getElementById("answer-text").value.trim();
    answers[question.id] = selected;
    if (index < questions.length - 1) renderGuidedStep(index + 1, answers);
    else await submitFlow(() => apiJson("/assessments/responses", { method: "POST", body: jsonBody({ versao_id: questionnaire.id, respostas: answers }) }), "Questionário concluído.");
  });
}

function renderAdaptationFlow() {
  flowProgress.style.width = "100%";
  flowStepLabel.textContent = "Acompanhamento";
  flowBody.innerHTML = `<div class="stack-sm"><h2 style="font:700 21px Manrope,sans-serif;color:#315B50;">Como você percebe sua adaptação ao tratamento?</h2><select id="adp-status" class="flow-textarea"><option value="Boa adaptação">Boa adaptação</option><option value="Adaptação estável">Adaptação estável</option><option value="Com algum desconforto">Com algum desconforto</option><option value="Dificuldade para seguir">Dificuldade para seguir</option></select><label class="toggle-row" style="background:#fff;padding:12px;border-radius:12px;border:1px solid rgba(49,91,80,.12);"><span>Sentiu algum efeito indesejado?</span><input type="checkbox" id="adp-efeito"></label><textarea id="adp-obs" class="flow-textarea" rows="3" placeholder="Observação complementar opcional..."></textarea><p class="muted-txt">Este registro será compartilhado com os profissionais vinculados. Não interrompa seu tratamento por conta própria.</p></div><button class="btn-primary" id="btn-adp-save">Enviar percepção</button>`;
  document.getElementById("btn-adp-save").addEventListener("click", async () => {
    await submitFlow(() => apiJson("/assessments/medication-adaptation", { method: "POST", body: jsonBody({ percepcao: document.getElementById("adp-status").value, efeito_indesejado: document.getElementById("adp-efeito").checked, observacao: document.getElementById("adp-obs").value.trim() || null }) }), "Percepção enviada para acompanhamento.");
  });
}

async function submitFlow(request, message) {
  const button = flowBody.querySelector("button.btn-primary:last-child");
  if (button) button.disabled = true;
  try { await request(); await loadPatientData(); renderFlowSuccess(message); }
  catch (error) { showToast(safeErrorMessage(error, "Não foi possível salvar seu registro.")); if (button) button.disabled = false; }
}

function renderMedsModal() {
  flowProgress.style.width = "100%";
  flowStepLabel.textContent = "Somente leitura";
  flowBody.innerHTML = `<div class="stack-sm"><h2 style="font:700 22px Manrope,sans-serif;color:#315B50;">Medicamentos cadastrados</h2>${appState.treatments.map((item) => `<div class="card-white"><span class="eyebrow-sm">${escapeHtml(item.status)} · início ${escapeHtml(item.data_inicio || "")}</span><h3>${escapeHtml(item.principio_ativo)} · ${escapeHtml(item.dose)}</h3><p class="muted-txt">Frequência: ${escapeHtml(item.frequencia)}</p></div>`).join("") || '<p class="muted-txt">Nenhum medicamento cadastrado no tratamento atual.</p>'}<div class="card-soft"><p class="muted-txt">Alterações de dose ou medicamentos são realizadas exclusivamente pelos profissionais autorizados.</p></div></div><button class="btn-primary" onclick="closeFlow()">Entendido</button>`;
}

function renderNotificationsModal() {
  flowProgress.style.width = "100%";
  flowStepLabel.textContent = "Central";
  flowBody.innerHTML = `<div class="stack-sm"><h2 style="font:700 22px Manrope,sans-serif;color:#315B50;">Notificações</h2>${appState.notifications.map((item) => `<div class="card-white"><span class="eyebrow-sm">${escapeHtml(item.canal)} · ${escapeHtml(item.status)}</span><p class="muted-txt" style="margin-top:4px;color:#243E37;">${escapeHtml(item.mensagem)}</p></div>`).join("") || '<p class="muted-txt">Nenhuma notificação disponível.</p>'}</div><button class="btn-primary" onclick="closeFlow()">Fechar</button>`;
}

function renderFlowSuccess(message) {
  flowBody.innerHTML = `<div style="margin:auto 0;text-align:center;display:flex;flex-direction:column;gap:14px;align-items:center;"><div style="width:68px;height:68px;border-radius:999px;background:#A8C5B5;display:grid;place-items:center;font-size:28px;color:#315B50;">✓</div><h2 style="font:700 22px Manrope,sans-serif;color:#315B50;">${escapeHtml(message)}</h2><p class="muted-txt">Seu registro foi salvo no histórico.</p></div><button class="btn-primary" onclick="closeFlow()">Voltar ao início</button>`;
  showToast("Registro salvo.");
}

document.getElementById("btn-go-login").addEventListener("click", () => {
  document.getElementById("screen-onboarding").classList.remove("active");
  document.getElementById("screen-login").classList.add("active");
});
document.getElementById("btn-back-onboard").addEventListener("click", () => {
  document.getElementById("screen-login").classList.remove("active");
  document.getElementById("screen-onboarding").classList.add("active");
});

const loginForm = document.getElementById("form-login");
loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = loginForm.querySelector("button[type=submit]");
  submit.disabled = true;
  try {
    const form = new FormData(loginForm);
    await signIn(String(form.get("email")), String(form.get("password")));
    await loadPatientData();
    document.getElementById("screen-login").classList.remove("active");
    document.getElementById("app-shell").classList.add("active");
  } catch (error) { showToast(safeErrorMessage(error, "Não foi possível autenticar ou carregar seus dados.")); }
  finally { submit.disabled = false; }
});

document.getElementById("btn-logout").addEventListener("click", async () => {
  await signOut();
  window.location.assign("../index.html");
});
document.querySelectorAll(".nav-btn").forEach((button) => button.addEventListener("click", () => switchTab(button.dataset.tab)));
document.querySelectorAll("[data-jump]").forEach((button) => button.addEventListener("click", () => switchTab(button.dataset.jump)));
document.getElementById("btn-start-checkin").addEventListener("click", () => openFlow("checkin"));
document.getElementById("btn-start-guided").addEventListener("click", () => openFlow("guided"));
document.getElementById("btn-open-meds").addEventListener("click", () => openFlow("meds"));
document.getElementById("btn-show-meds-profile").addEventListener("click", () => openFlow("meds"));
document.getElementById("btn-open-notifications").addEventListener("click", () => openFlow("notifications"));
document.getElementById("pending-professional-links-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-link-id][data-decision]");
  if (!button) return;
  button.disabled = true;
  try {
    await apiJson(`/access-management/my-professional-requests/${encodeURIComponent(button.dataset.linkId)}/decision`, { method: "POST", body: jsonBody({ decisao: button.dataset.decision }) });
    await loadPatientData();
    showToast(button.dataset.decision === "aprovada" ? "Vínculo confirmado." : "Solicitação recusada.");
  } catch (error) { showToast(safeErrorMessage(error)); button.disabled = false; }
});
document.querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
  document.querySelectorAll(".chip").forEach((item) => item.classList.remove("active"));
  chip.classList.add("active"); appState.filter = chip.dataset.filter; renderHomeAndLists();
}));

renderHomeAndLists();
getAccessToken().then((token) => token ? loadPatientData().then(() => {
  document.getElementById("screen-onboarding").classList.remove("active");
  document.getElementById("screen-login").classList.remove("active");
  document.getElementById("app-shell").classList.add("active");
}) : null).catch(() => signOut());
