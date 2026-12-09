// Client HTTP de l'API. Règles de sécurité (ADR-0004, défi B-D4/A07) :
// - jeton d'accès gardé EN MÉMOIRE seulement (jamais localStorage : vulnérable au XSS);
// - jeton de rafraîchissement dans un témoin httpOnly + SameSite=Strict, invisible au JavaScript;
// - un 401 « token_expired » déclenche un seul rafraîchissement puis la requête est rejouée.

const BASE = "/api/v1";
let accessToken = null;
let refreshing = null;
const listeners = new Set();

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.detail || `HTTP ${status}`);
    this.status = status;
    this.code = body?.code || `http_${status}`;
    this.body = body || {};
  }
}

export function setAccessToken(token) {
  accessToken = token;
  listeners.forEach((fn) => fn(token));
}

export function onTokenChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export async function refreshSession() {
  // Un seul rafraîchissement à la fois, même si plusieurs requêtes échouent ensemble.
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" })
      .then(async (r) => {
        if (!r.ok) {
          setAccessToken(null);
          return null;
        }
        const data = await r.json();
        setAccessToken(data.access_token);
        return data;
      })
      .catch(() => null)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

export async function api(path, { method = "GET", body, form, raw = false, retry = true } = {}) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: payload, credentials: "include" });
  } catch {
    throw new ApiError(0, { code: "network_error", detail: "Network error" });
  }
  if (res.status === 401 && retry && accessToken) {
    const err = await res
      .clone()
      .json()
      .catch(() => ({}));
    if (err.code === "token_expired" && (await refreshSession())) {
      return api(path, { method, body, form, raw, retry: false });
    }
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new ApiError(res.status, err);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

export const get = (p) => api(p);
export const post = (p, body) => api(p, { method: "POST", body: body ?? {} });
export const put = (p, body) => api(p, { method: "PUT", body });
export const patch = (p, body) => api(p, { method: "PATCH", body });
export const del = (p) => api(p, { method: "DELETE" });

export function qs(params) {
  const s = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "" && v !== false) s.set(k, v);
  });
  const str = s.toString();
  return str ? `?${str}` : "";
}
