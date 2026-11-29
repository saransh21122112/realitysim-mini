// DOM, API and formatting helpers. All dynamic text goes through text nodes (never innerHTML).
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key in el && key !== "list") el[key] = value;
    else el.setAttribute(key, value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export async function api(path, options) {
  const response = await fetch(path, options && {
    ...options, headers: { "Content-Type": "application/json" },
    body: options.body && JSON.stringify(options.body),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status})`);
    error.fields = Array.isArray(body?.detail)
      ? body.detail.map((d) => ({ field: d.field ?? d.loc?.slice(1).join("."), message: d.message ?? d.msg })) : null;
    throw error;
  }
  return body;
}

const number = (v, digits) => v.toLocaleString(undefined, { maximumFractionDigits: digits });

export function format(value, metric = {}) {
  if (value === null || value === undefined) return "–";
  if (metric.unit === "%" || metric.kind === "proportion") return `${(value * 100).toFixed(1)}%`;
  const text = number(value, Math.abs(value) >= 100 ? 0 : 2);
  if (metric.unit === "$") return value < 0 ? `-$${text.slice(1)}` : `$${text}`;
  return metric.unit ? `${text} ${metric.unit}` : text;
}

export const count = (v) => number(v ?? 0, 0);
export const seconds = (s) => s === null || s === undefined ? "–"
  : s < 90 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
export const statusBadge = (s) => h("span", { className: `status ${s}` }, s.replace("_", " "));
export const stat = (label, value, note) =>
  h("div", { className: "stat" }, h("span", {}, label), h("b", {}, value), note ? h("small", {}, note) : null);
export const table = (head, rows) => h("div", { className: "scroll" }, h("table", {},
  h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))),
  h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => c instanceof HTMLTableCellElement ? c : h("td", {}, c)))))));
export const decisionItem = (d) =>
  h("li", {}, h("time", {}, `${d.elapsed_s.toFixed(1)} s`), h("b", {}, `${d.action.replace("_", " ")}: `), d.reason);
