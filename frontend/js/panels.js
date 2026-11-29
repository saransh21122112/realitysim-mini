// Floating panels: collapse, and drag by the title bar. Positions persist per browser.
import { h } from "./util.js";

const KEY = "realitysim.panels";
const saved = () => { try { return JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch { return {}; } };
const remember = (id, patch) => {
  const all = saved();
  all[id] = { ...all[id], ...patch };
  try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* storage unavailable: positions just reset */ }
};

export function makePanel(element) {
  const body = h("div", { className: "body" });
  const toggle = h("button", { type: "button", "aria-expanded": "true", "aria-label": `Collapse ${element.dataset.title}` }, "–");
  const grip = h("div", { className: "grip" }, h("h2", {}, element.dataset.title), toggle);
  element.append(grip, body);
  const setCollapsed = (on) => {
    element.classList.toggle("collapsed", on);
    toggle.textContent = on ? "+" : "–";
    toggle.setAttribute("aria-expanded", String(!on));
  };
  toggle.onclick = () => {
    const on = !element.classList.contains("collapsed");
    setCollapsed(on);
    remember(element.id, { collapsed: on });
  };
  const place = (x, y) => {
    const left = Math.min(Math.max(0, x), innerWidth - 80), top = Math.min(Math.max(0, y), innerHeight - 36);
    Object.assign(element.style, { left: `${left}px`, top: `${top}px`, right: "auto", bottom: "auto", translate: "none" });
  };
  grip.addEventListener("pointerdown", (down) => {
    if (down.target.closest("button") || innerWidth <= 1000) return;
    const box = element.getBoundingClientRect();
    element.style.width = `${box.width}px`;
    const move = (e) => place(e.clientX - down.clientX + box.left, e.clientY - down.clientY + box.top);
    const up = () => {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", up);
      const now = element.getBoundingClientRect();
      remember(element.id, { x: now.left, y: now.top, w: now.width });
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", up);
  });
  grip.addEventListener("dblclick", () => { // return to the docked position
    element.removeAttribute("style");
    remember(element.id, { x: undefined, y: undefined });
  });
  const state = saved()[element.id];
  if (state?.collapsed) setCollapsed(true);
  if (state?.x !== undefined && innerWidth > 1000) { element.style.width = `${state.w}px`; place(state.x, state.y); }
  return body;
}

let timer;
export function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => { el.hidden = true; }, 7000);
}
export const errorText = (e) => e.fields ? e.fields.map((f) => `${f.field}: ${f.message}`).join("\n") : e.message;
