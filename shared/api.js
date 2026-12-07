const configuredApiBase = window.ALENTO_API_BASE_URL;
const localApiBase = `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
export const API_BASE_URL = String(configuredApiBase || (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1" ? localApiBase : "/api/v1")).replace(/\/$/, "");

const SESSION_KEY = "alento-auth-session";
let configPromise;

async function authConfig() {
  if (!configPromise) {
    configPromise = fetch(`${API_BASE_URL}/auth/config`, { headers: { Accept: "application/json" } })
      .then(async (response) => {
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.detail || "Nao foi possivel carregar a configuracao de acesso.");
        }
        return response.json();
      })
      .catch((error) => {
        configPromise = null;
        if (error instanceof TypeError) {
          throw new Error(`API indisponivel em ${API_BASE_URL}. Inicie o backend FastAPI e tente novamente.`);
        }
        throw error;
      });
  }
  return configPromise;
}

function readSession() {
  try { return JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null"); }
  catch { return null; }
}

function saveSession(session) {
  if (!session?.access_token) {
    sessionStorage.removeItem(SESSION_KEY);
    return;
  }
  const now = Math.floor(Date.now() / 1000);
  session.expires_at ||= now + Number(session.expires_in || 3600);
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

async function authRequest(path, body, accessToken) {
  const config = await authConfig();
  const headers = { apikey: config.supabase_publishable_key, "Content-Type": "application/json" };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let response;
  try {
    response = await fetch(`${config.supabase_url.replace(/\/$/, "")}/auth/v1/${path}`, {
      method: "POST", headers, body: body ? JSON.stringify(body) : undefined
    });
  } catch {
    throw new Error("Nao foi possivel conectar ao servico de acesso. Verifique sua conexao e tente novamente.");
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.msg || payload.message || payload.error_description || payload.error || "Falha na autenticacao.");
  return payload;
}

async function authResource(path, { method = "GET", body, accessToken } = {}) {
  const config = await authConfig();
  const headers = { apikey: config.supabase_publishable_key, Authorization: `Bearer ${accessToken}`, Accept: "application/json" };
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(`${config.supabase_url.replace(/\/$/, "")}/auth/v1/${path}`, {
    method, headers, body: body ? JSON.stringify(body) : undefined
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.msg || payload.message || payload.error_description || "Falha na solicitacao de acesso.");
  return payload;
}

export async function signIn(email, password) {
  const session = await authRequest("token?grant_type=password", { email: email.trim(), password });
  saveSession(session);
  return session;
}

export async function signOut() {
  const session = readSession();
  if (session?.access_token) {
    try { await authRequest("logout", null, session.access_token); } catch { /* local session is still cleared */ }
  }
  saveSession(null);
}

async function refreshSession(session) {
  if (!session?.refresh_token) return null;
  try {
    const refreshed = await authRequest("token?grant_type=refresh_token", { refresh_token: session.refresh_token });
    saveSession(refreshed);
    return refreshed;
  } catch {
    saveSession(null);
    return null;
  }
}

export async function getAccessToken() {
  let session = readSession();
  if (!session) return null;
  if (Number(session.expires_at || 0) <= Math.floor(Date.now() / 1000) + 60) session = await refreshSession(session);
  return session?.access_token || null;
}

export async function setPassword(password) {
  const accessToken = await getAccessToken();
  if (!accessToken) throw new Error("O convite expirou. Solicite um novo convite à administração.");
  return authResource("user", { method: "PUT", accessToken, body: { password } });
}

export function restoreAuthCallback() {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const accessToken = params.get("access_token");
  const type = params.get("type");
  if (!accessToken || !type) return null;
  saveSession({
    access_token: accessToken,
    refresh_token: params.get("refresh_token"),
    token_type: params.get("token_type") || "bearer",
    expires_in: Number(params.get("expires_in") || 3600)
  });
  window.history.replaceState({}, document.title, `${window.location.pathname}${window.location.search}`);
  return { type };
}

export async function api(path, options = {}) {
  const token = await getAccessToken();
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`, { ...options, headers });
  if (response.status === 401 && readSession()?.refresh_token) {
    const refreshed = await refreshSession(readSession());
    if (refreshed?.access_token) {
      headers.set("Authorization", `Bearer ${refreshed.access_token}`);
      return fetch(`${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`, { ...options, headers });
    }
  }
  return response;
}

export async function apiJson(path, options) {
  const response = await api(path, options);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(formatApiErrorDetail(payload.detail) || formatApiErrorDetail(payload.message) || `Falha na API (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return payload;
}

function formatApiErrorDetail(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((issue) => {
      const field = Array.isArray(issue?.loc) ? issue.loc.at(-1) : null;
      const fieldLabels = {
        principio_ativo: "Princípio ativo",
        nome_comercial: "Nome comercial",
        codigo_atc: "Código ATC",
        forma_farmaceutica: "Forma farmacêutica",
        concentracao: "Concentração",
        via_administracao: "Via"
      };
      const label = fieldLabels[field] || (field ? String(field).replaceAll("_", " ") : "Dados enviados");
      const message = issue?.msg === "Field required" ? "campo obrigatório" : String(issue?.msg || "valor inválido");
      return `${label}: ${message}`;
    }).join(". ");
  }
  if (detail && typeof detail === "object") return String(detail.message || detail.detail || "");
  return "";
}

export function jsonBody(value) { return JSON.stringify(value); }

export function safeErrorMessage(error, fallback = "Não foi possível concluir agora. Tente novamente em instantes.") {
  const message = String(error?.message || "").trim();
  if (/api indispon[ií]vel|failed to fetch|networkerror|load failed|fetch failed|err_connection_refused|não foi possível conectar|nao foi possivel conectar/i.test(message)) {
    return "Não foi possível conectar ao serviço no momento. Tente novamente em instantes.";
  }
  if (/invalid login credentials|invalid email or password/i.test(message)) {
    return "E-mail ou senha inválidos. Confira os dados e tente novamente.";
  }
  if (/secret api key|service_role|traceback|internal server error/i.test(message)) return fallback;
  return message || fallback;
}
