// Typed commands. The server proposes a configuration; nothing runs until the user confirms it.
import { api, h } from "./util.js";
import { errorText, toast } from "./panels.js";

export function buildCommand(form, card, onAccept) {
  const input = h("input", { type: "text", maxLength: 1000, "aria-label": "Describe a simulation",
    placeholder: "Describe a simulation, e.g. 20 vehicles, 5 warehouses, 500 orders with traffic congestion" });
  form.append(input, h("button", { type: "submit", className: "primary" }, "Interpret"));
  const close = () => { card.hidden = true; };
  const section = (title, items) => items.length ? [h("h3", {}, title), h("ul", { className: "feed" }, items.map((t) => h("li", {}, t)))] : [];

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (input.value.trim().length < 3) return;
    try {
      const r = await api("/api/interpret", { method: "POST", body: { text: input.value } });
      card.hidden = false;
      if (!r.understood) {
        card.replaceChildren(h("p", { className: "warn" }, r.message),
          h("ul", {}, (r.choices ?? []).map((c) => h("li", {}, `${c.name}: try “${c.keywords.join("”, “")}”`))),
          h("button", { type: "button", onclick: close }, "Close"));
        return;
      }
      card.replaceChildren(
        h("h2", { style: "margin-top:0" }, r.scenario_name), h("p", {}, r.plan),
        ...section("From your words", [...r.given.map((g) => `${g.label}: ${g.value}`),
          ...r.conditions.map((c) => `“${c.phrase}” sets ${c.label}: ${c.value}`)]),
        ...section("Assumed", r.assumed.map((a) => `${a.label}: ${a.value}, ${a.reason}`)),
        ...section("Not specified, using defaults", r.defaults.map((d) => `${d.label}: ${d.value}`)),
        ...section("Notes", r.notes), h("p", { className: "muted" }, r.interpreter),
        h("div", { className: "row" },
          h("button", { type: "button", className: "primary", onclick: () => { close(); onAccept(r); } }, "Initialise and run"),
          h("button", { type: "button", onclick: close }, "Discard")));
    } catch (error) { toast(errorText(error)); }
  });
  return { focus: () => input.focus() };
}
