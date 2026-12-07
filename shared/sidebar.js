import { icon } from "./icons.js";
import { safeErrorMessage, signOut } from "./api.js";

const body = document.body;
const portal = body.dataset.portal || "professional";
const currentPage = body.dataset.page || "dashboard";
const isAdmin = portal === "admin";
const shell = document.querySelector(".shell");
const { requireAuth } = await import("./auth-gate.js");
await requireAuth(isAdmin ? "admin" : "professional");

let clinicalState;
let ROLE_CONFIG;
let initializeProfessionalWorkspace;
let workspaceError;
if (!isAdmin) {
  ({ clinicalState, ROLE_CONFIG, initializeProfessionalWorkspace } = await import("../web-professional/scripts/data.js"));
  try { await initializeProfessionalWorkspace(); }
  catch (error) { workspaceError = error; }
}

const professionalItems = [
  ["dashboard", "Dashboard Clínico", "index.html"],
  ["patients", "Pacientes Vinculados", "patients.html"],
  ["medications", "Psicotrópicos & Tratamentos", "medications.html"],
  ["interactions", "Verificador de Interações", "interactions.html"],
  ["history", "Histórico & Evolução", "history.html"],
  ["alerts", "Alertas & Programações", "alerts.html"]
];
const adminItems = [
  ["dashboard", "Dashboard & Indicadores", "dashboard"],
  ["patients", "Pacientes", "patients"],
  ["control", "Controle", "control"],
  ["professionals", "Profissionais", "professionals"],
  ["links", "Vínculos & Acessos", "links"],
  ["forms", "Questionários & Programações", "questionnaires"],
  ["alerts", "Regras de Alertas", "alerts"],
];
const icons = Object.fromEntries(["dashboard", "patients", "medications", "interactions", "history", "alerts", "professionals", "links", "forms", "chevron"].map((name) => [name, icon(name)]));
const items = isAdmin ? adminItems : professionalItems;
const navMarkup = items.map(([key, label, destination]) => {
  const active = isAdmin ? key === "dashboard" : key === currentPage;
  return isAdmin
    ? `<button class="menu-item${active ? " active" : ""}" data-view="${destination}" aria-label="${label}" title="${label}">${icons[key] || icon("professionals")}<span class="menu-label">${label}</span></button>`
    : `<a class="menu-link${active ? " active" : ""}" href="./${destination}" aria-label="${label}" title="${label}" ${active ? 'aria-current="page"' : ""}>${icons[key]}<span class="menu-label">${label}</span></a>`;
}).join("");

const role = ROLE_CONFIG?.[clinicalState?.activeRole];
const roleBox = isAdmin ? "" : `<div class="role-box"><label>Perfil autenticado</label><strong>${role?.label || "Profissional"}</strong><p class="role-hint">${role?.hint || "Acesso definido pelos papeis e vinculos cadastrados."}</p></div>`;
const footer = `<div class="sidebar-foot">${isAdmin ? `<div class="badge-lgpd"><strong>Escopo Administrativo</strong><p>Sem acesso irrestrito ao conteúdo clínico. Acesso por perfil e permissões.</p></div>` : ""}<button class="btn-sm" type="button" id="portal-logout">Encerrar sessão</button></div>`;
const subtitle = isAdmin ? "Administração" : "Plataforma Clínica";

shell.insertAdjacentHTML("afterbegin", `
  <aside class="sidebar" id="portal-sidebar" aria-label="Menu principal">
    <div class="sidebar-head">
      <a href="../index.html" class="brand" aria-label="PSICOINTERAÇÕES — voltar ao portal">
        <img src="../assets/psicointeracoes-mark.png" alt="">
        <span class="brand-copy"><strong>PSICOINTERAÇÕES</strong><span>${subtitle}</span></span>
      </a>
      <button class="sidebar-toggle" type="button" aria-label="Recolher menu lateral" aria-expanded="true" title="Recolher menu lateral">${icons.chevron}</button>
    </div>
    ${roleBox}
    <nav class="menu" aria-label="${isAdmin ? "Módulos administrativos" : "Módulos clínicos"}">${navMarkup}</nav>
    ${footer}
  </aside>
  <button class="sidebar-backdrop" type="button" aria-label="Fechar navegação"></button>`);

const sidebar = document.getElementById("portal-sidebar");
const collapseToggle = sidebar.querySelector(".sidebar-toggle");
const mobileToggle = document.querySelector(".mobile-sidebar-toggle");
const backdrop = document.querySelector(".sidebar-backdrop");
const mobileQuery = window.matchMedia("(max-width: 1020px)");

function setCollapsed(collapsed) {
  shell.classList.toggle("sidebar-collapsed", collapsed);
  collapseToggle.setAttribute("aria-expanded", String(!collapsed));
  collapseToggle.setAttribute("aria-label", collapsed ? "Expandir menu lateral" : "Recolher menu lateral");
  collapseToggle.title = collapsed ? "Expandir menu lateral" : "Recolher menu lateral";
  try { localStorage.setItem("alento-sidebar-collapsed", String(collapsed)); } catch { /* Storage is optional. */ }
}
function closeDrawer() {
  shell.classList.remove("sidebar-open");
  mobileToggle?.setAttribute("aria-expanded", "false");
  mobileToggle?.setAttribute("aria-label", "Abrir navegação");
}
try { setCollapsed(localStorage.getItem("alento-sidebar-collapsed") === "true"); }
catch { setCollapsed(false); }

collapseToggle.addEventListener("click", () => mobileQuery.matches ? closeDrawer() : setCollapsed(!shell.classList.contains("sidebar-collapsed")));
mobileToggle?.addEventListener("click", () => {
  const open = shell.classList.toggle("sidebar-open");
  mobileToggle.setAttribute("aria-expanded", String(open));
  mobileToggle.setAttribute("aria-label", open ? "Fechar navegação" : "Abrir navegação");
});
backdrop.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });
sidebar.querySelectorAll(".menu-link, .menu-item").forEach((item) => item.addEventListener("click", closeDrawer));

if (isAdmin) {
  sidebar.querySelectorAll(".menu-item").forEach((button) => button.addEventListener("click", () => {
    document.querySelectorAll(".menu-item").forEach((item) => item.classList.remove("active"));
    document.querySelectorAll(".view").forEach((view) => view.classList.remove("active"));
    button.classList.add("active");
    document.getElementById(`view-${button.dataset.view}`)?.classList.add("active");
    document.getElementById("view-title").textContent = button.textContent.trim();
  }));
} else {
  const patient = clinicalState.patients.find((item) => item.id === clinicalState.activePatientId);
  const pill = document.getElementById("active-patient-pill");
  if (pill) pill.textContent = patient ? `Paciente selecionado: ${patient.nome}` : "Nenhum paciente com vínculo ativo";
}

document.getElementById("portal-logout").addEventListener("click", async () => {
  await signOut();
  window.location.assign("../index.html");
});

if (!isAdmin && !workspaceError) {
  let navigationId = 0;
  let pendingNavigation;
  let renderedPath = window.location.pathname;

  async function openProfessionalPage(url, { addHistory = true } = {}) {
    if (url.pathname === renderedPath) {
      pendingNavigation?.abort();
      navigationId++;
      return;
    }
    pendingNavigation?.abort();
    const controller = new AbortController();
    pendingNavigation = controller;
    const currentId = ++navigationId;
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) throw new Error(`Não foi possível abrir esta seção (${response.status}).`);
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const nextWorkspace = page.querySelector("main.workspace");
    const script = page.querySelector('script[type="module"][src]');
    if (!nextWorkspace || !script || currentId !== navigationId) return;

    const patient = clinicalState.patients.find((item) => item.id === clinicalState.activePatientId);
    const pill = nextWorkspace.querySelector("#active-patient-pill");
    if (pill) pill.textContent = patient ? `Paciente selecionado: ${patient.nome}` : "Nenhum paciente com vínculo ativo";
    document.querySelector("main.workspace").replaceWith(nextWorkspace);
    renderedPath = url.pathname;
    document.body.dataset.page = page.body.dataset.page;
    document.title = page.title;
    sidebar.querySelectorAll(".menu-link").forEach((link) => {
      const active = new URL(link.href).pathname === url.pathname;
      link.classList.toggle("active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    if (addHistory) window.history.pushState({ professionalPage: true }, "", url);
    const scriptUrl = new URL(script.getAttribute("src"), url);
    scriptUrl.searchParams.set("navigation", String(currentId));
    await import(scriptUrl.href);
    window.scrollTo(0, 0);
  }

  sidebar.querySelectorAll(".menu-link").forEach((link) => link.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openProfessionalPage(new URL(link.href)).catch((error) => {
      if (error.name === "AbortError") return;
      if (renderedPath === new URL(link.href).pathname) {
        window.location.assign(link.href);
        return;
      }
      const toast = document.getElementById("toast");
      if (toast) { toast.textContent = safeErrorMessage(error); toast.classList.add("show"); }
    });
  }));

  window.addEventListener("popstate", () => {
    openProfessionalPage(new URL(window.location.href), { addHistory: false }).catch((error) => {
      if (error.name === "AbortError") return;
      window.location.reload();
    });
  });
}

if (workspaceError) {
  const workspace = document.querySelector(".workspace");
  workspace.querySelectorAll(".page-view").forEach((view) => { view.hidden = true; });
  const notice = document.createElement("section");
  notice.className = "workspace-error panel";
  notice.innerHTML = '<h2>Ambiente profissional indisponível</h2><p></p><a href="../index.html">Voltar ao portal</a>';
  const detail = safeErrorMessage(workspaceError, "Não foi possível carregar o ambiente profissional.");
  notice.querySelector("p").textContent = /situacao cadastral profissional/i.test(detail)
    ? "Seu perfil profissional aguarda habilitação pela administração. O acesso clínico será liberado após a ativação."
    : detail;
  workspace.querySelector(".topbar").insertAdjacentElement("afterend", notice);
}
if (!isAdmin) document.documentElement.classList.add("professional-ready");
