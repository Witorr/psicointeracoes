import { apiJson, jsonBody, restoreAuthCallback, safeErrorMessage, setPassword } from "./api.js";

const form = document.getElementById("invite-form");
const message = document.getElementById("invite-message");
const button = form.querySelector("button");
const callback = restoreAuthCallback();
const confirmation = document.getElementById("invite-link-confirmation");
const linkList = document.getElementById("invite-link-list");

function destinationFor(profile) {
  return profile.roles?.includes("paciente")
    ? "./mobile-patient/index.html"
    : profile.roles?.some((role) => ["administrador", "administrador_tecnico"].includes(role))
      ? "./web-admin/index.html"
      : "./web-professional/index.html";
}

async function offerProfessionalRequests(profile) {
  if (!profile.roles?.includes("paciente")) return false;
  const result = await apiJson("/access-management/my-professional-requests");
  const requests = result.items || [];
  if (!requests.length) return false;
  form.hidden = true;
  confirmation.hidden = false;
  document.getElementById("invite-continue").addEventListener("click", () => window.location.replace(destinationFor(profile)), { once: true });
  for (const request of requests) {
    const row = document.createElement("div");
    row.className = "invite-request";
    const name = document.createElement("strong");
    name.textContent = request.profissional_nome || "Profissional";
    const buttons = document.createElement("div");
    for (const [label, decision] of [["Confirmar vínculo", "aprovada"], ["Recusar", "rejeitada"]]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.addEventListener("click", async () => {
        buttons.querySelectorAll("button").forEach((item) => { item.disabled = true; });
        try {
          await apiJson(`/access-management/my-professional-requests/${encodeURIComponent(request.id)}/decision`, { method: "POST", body: jsonBody({ decisao: decision }) });
          row.remove();
          if (!linkList.children.length) window.location.replace(destinationFor(profile));
        } catch (error) {
          document.getElementById("invite-link-error").textContent = safeErrorMessage(error);
          buttons.querySelectorAll("button").forEach((item) => { item.disabled = false; });
        }
      });
      buttons.append(button);
    }
    row.append(name, buttons);
    linkList.append(row);
  }
  return true;
}

if (callback?.type !== "invite") {
  form.hidden = true;
  message.textContent = "Este convite não é válido ou já expirou. Solicite um novo à administração.";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(form);
  const password = String(data.get("password") || "");
  if (password !== String(data.get("confirm_password") || "")) {
    message.textContent = "As senhas não conferem.";
    return;
  }
  button.disabled = true;
  message.textContent = "";
  try {
    await setPassword(password);
    const profile = await apiJson("/auth/me");
    let awaitingDecision = false;
    try { awaitingDecision = await offerProfessionalRequests(profile); }
    catch { /* The patient can decide later in the mobile profile. */ }
    if (!awaitingDecision) {
      message.className = "success";
      message.textContent = "Acesso ativado. Redirecionando...";
      window.location.replace(destinationFor(profile));
    }
  } catch (error) {
    message.textContent = safeErrorMessage(error, "Não foi possível ativar o acesso. Solicite um novo convite à administração.");
  } finally {
    button.disabled = false;
  }
});
