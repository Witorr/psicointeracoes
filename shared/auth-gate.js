import { apiJson, safeErrorMessage, signIn } from "./api.js";

const ROLE_SETS = {
  admin: new Set(["administrador", "administrador_tecnico"]),
  professional: new Set(["profissional"])
};

function mountGate() {
  document.documentElement.classList.add("auth-pending");
  const style = document.createElement("style");
  style.textContent = `
    .auth-pending body > :not(#alento-auth-gate) { visibility:hidden !important; }
    #alento-auth-gate { position:fixed; inset:0; z-index:99999; display:grid; place-items:center; padding:24px; background:#f4f1e9; color:#21493f; font:15px Inter,system-ui,sans-serif; }
    #alento-auth-gate * { box-sizing:border-box; }
    #alento-auth-gate .auth-card { width:min(100%,420px); padding:30px; background:#fff; border:1px solid #d9e2dc; border-radius:18px; box-shadow:0 20px 60px #173b3015; }
    #alento-auth-gate .auth-brand { display:block; width:72px; height:72px; object-fit:contain; margin-bottom:14px; }
    #alento-auth-gate h1 { margin:0 0 8px; font-size:24px; } #alento-auth-gate p { color:#66847a; line-height:1.55; }
    #alento-auth-gate label { display:grid; gap:7px; margin-top:16px; font-size:13px; color:#496e62; }
    #alento-auth-gate input { min-height:44px; padding:10px 12px; border:1px solid #cad8d0; border-radius:10px; color:#21493f; font:inherit; }
    #alento-auth-gate button { width:100%; min-height:46px; margin-top:20px; border:0; border-radius:10px; background:#315b50; color:white; font:600 15px Inter,system-ui,sans-serif; cursor:pointer; }
    #alento-auth-gate button:disabled { opacity:.65; cursor:wait; }
    #alento-auth-gate .auth-error { color:#a8453e; min-height:20px; font-size:13px; }
  `;
  document.head.append(style);
  const gate = document.createElement("section");
  gate.id = "alento-auth-gate";
  gate.innerHTML = "";
  document.body.append(gate);
  return gate;
}

function showSignIn(gate, onSubmit) {
  gate.innerHTML = `<form class="auth-card"><img class="auth-brand" src="../assets/psicointeracoes-mark.png" alt=""><h1>Acesso PSICOINTERAÇÕES</h1><p>Entre com a conta vinculada ao seu perfil. A administração libera novos acessos por convite.</p><label>E-mail<input name="email" type="email" autocomplete="username" required></label><label>Senha<input name="password" type="password" autocomplete="current-password" minlength="8" required></label><p class="auth-error" role="alert"></p><button type="submit">Entrar</button></form>`;
  gate.querySelector("form").addEventListener("submit", onSubmit);
}

function showAuthError(gate, message) {
  gate.innerHTML = `<div class="auth-card"><h1>Acesso indisponível</h1><p></p></div>`;
  gate.querySelector("p").textContent = message;
}

export async function requireAuth(portal) {
  const allowedRoles = ROLE_SETS[portal];
  if (!allowedRoles) throw new Error("Perfil de acesso nao reconhecido.");
  const gate = mountGate();

  const acceptCurrentSession = async () => {
    const profile = await apiJson("/auth/me");
    if (!profile.roles?.some((role) => allowedRoles.has(role))) {
      const error = new Error("Esta conta nao tem acesso a este perfil.");
      error.status = 403;
      throw error;
    }
    document.documentElement.classList.remove("auth-pending");
    gate.remove();
    return profile;
  };

  try {
    return await acceptCurrentSession();
  } catch (error) {
    if (error.status === 401) {
      return new Promise((resolve) => showSignIn(gate, async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const button = form.querySelector("button[type=submit]");
        const message = form.querySelector(".auth-error");
        button.disabled = true;
        message.textContent = "";
        try {
          const data = new FormData(form);
          await signIn(String(data.get("email")), String(data.get("password")));
          resolve(await acceptCurrentSession());
        } catch (loginError) {
          if (loginError.status && loginError.status !== 401 && loginError.status !== 403) {
            showAuthError(gate, safeErrorMessage(loginError, "Não foi possível validar o acesso agora."));
          } else {
            const activeMessage = gate.querySelector(".auth-error");
            if (activeMessage) activeMessage.textContent = safeErrorMessage(loginError, "Não foi possível entrar. Confira os dados ou solicite ajuda à administração.");
          }
        } finally {
          const activeButton = gate.querySelector("button[type=submit]");
          if (activeButton) activeButton.disabled = false;
        }
      }));
    }
    showAuthError(gate, safeErrorMessage(error, "Não foi possível validar sua sessão."));
    throw error;
  }
}
