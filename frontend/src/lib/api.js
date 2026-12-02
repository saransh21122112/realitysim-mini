export async function api(path, options) {
  const response = await fetch(path, options && {
    ...options, headers: { "Content-Type": "application/json" },
    body: options.body && JSON.stringify(options.body),
  });
  const body = await response.json().catch(() => null);
  if (response.status === 401 && !path.startsWith("/api/auth/")) dispatchEvent(new Event("auth-expired")); // session ended: show the sign-in screen
  if (!response.ok) {
    const error = new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status})`);
    error.fields = Array.isArray(body?.detail)
      ? body.detail.map((d) => ({ field: d.field ?? d.loc?.slice(1).join("."), message: d.message ?? d.msg })) : null;
    throw error;
  }
  return body;
}

export const errorText = (e) => e.fields ? e.fields.map((f) => `${f.field}: ${f.message}`).join("\n") : e.message;

const number = (v, digits) => v.toLocaleString(undefined, { maximumFractionDigits: digits });

export function format(value, metric = {}) {
  if (value === null || value === undefined) return "–";
  if (metric.unit === "%" || metric.kind === "proportion") return `${(value * 100).toFixed(1)}%`;
  const text = number(Math.abs(value), Math.abs(value) >= 100 ? 0 : 2);
  const sign = value < 0 ? "-" : "";
  if (metric.unit === "$") return `${sign}$${text}`;
  return metric.unit ? `${sign}${text} ${metric.unit}` : sign + text;
}

export const count = (v) => number(v ?? 0, 0);
export const seconds = (s) => s === null || s === undefined ? "–"
  : s < 90 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
export const socketUrl = (path) => `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${path}`;
export const stored = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
export const store = (key, value) => { try { localStorage.setItem(key, value); } catch { /* not persisted */ } };
