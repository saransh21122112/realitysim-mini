// Turns a spoken (or typed) sentence into an app action. Pure function, so it is testable without a microphone.
// Control words must be the WHOLE sentence; anything longer that does not match goes to the interpreter.
const NUMBERS = { zero: 0, one: 1, two: 2, to: 2, too: 2, three: 3, four: 4, for: 4, five: 5, six: 6, seven: 7, eight: 8,
  nine: 9, ten: 10, twenty: 20, thirty: 30, half: 0.5, quarter: 0.25 };

const CONTROLS = [
  [/^(play|start|resume|continue)( the)?( simulation)?$/, { type: "send", command: { cmd: "play" }, say: "Playing" }],
  [/^(pause|stop|hold)( the)?( simulation)?$/, { type: "send", command: { cmd: "pause" }, say: "Paused" }],
  [/^(step|next step|step forward)$/, { type: "send", command: { cmd: "step" }, say: "Stepped forward" }],
  [/^reset( the)?( simulation)?$/, { type: "send", command: { cmd: "reset" }, say: "Reset" }],
  [/^(replay|play again|restart)$/, { type: "replay", say: "Replaying" }],
  [/^(faster|speed up)$/, { type: "faster", factor: 2, say: "Faster" }],
  [/^(slower|slow down)$/, { type: "faster", factor: 0.5, say: "Slower" }],
  [/^run( the)?( experiments?| simulations?| analysis)?$/, { type: "run", say: "Running experiments" }],
  [/^cancel( the)?( run| experiment)?$/, { type: "cancel", say: "Cancelling" }],
  [/^(build|create|show|preview)( the)? world$/, { type: "build", say: "Building the world" }],
  [/^(show|open)( the| my)? (results|analysis)$/, { type: "results", say: "Opening results" }],
  [/^(show|open)( the| my)? (history|saved experiments|observatory)$/, { type: "history", say: "Opening saved experiments" }],
  [/^(close|go back|back|return)( to( the)? chamber)?$/, { type: "close", say: "Back to the chamber" }],
  [/^(switch to )?(light|day) (mode|theme)$/, { type: "theme", theme: "light", say: "Light mode" }],
  [/^(switch to )?(dark|night) (mode|theme)$/, { type: "theme", theme: "dark", say: "Dark mode" }],
  [/^(reset|center|centre|recenter|recentre)( the)? (view|camera)$/, { type: "view", say: "View reset" }],
  [/^(open|show)( the)? settings$/, { type: "settings", say: "Settings" }],
  [/^(help|what can i say|show commands|voice commands)$/, { type: "help", say: "Here is what you can say" }],
  [/^(confirm|yes|yes run it|run it|go ahead|initiali[sz]e)$/, { type: "confirm", say: "Confirmed" }],
  [/^(discard|no|never mind|dismiss)$/, { type: "discard", say: "Discarded" }],
];

const FILLER = new Set(["the", "a", "an", "of", "to", "by", "set", "x", "and", "or", "for", "from", "its", "number", "normal", "level", "share", "days"]);
const words = (text) => text.toLowerCase().replace(/\(.*?\)/g, " ").split(/[^a-z]+/)
  .filter((w) => w && !FILLER.has(w)).map((w) => w.replace(/s$/, ""));

export function clean(sentence) {
  return sentence.toLowerCase().replace(/[.,!?]/g, " ").replace(/^(\s*(computer|please|ok|okay|hey)\b)+/, "")
    .replace(/\bplease\s*$/, "").replace(/\s+/g, " ").trim();
}

const numberIn = (text) => {
  const digits = text.match(/\d+(\.\d+)?/);
  if (digits) return Number(digits[0]);
  const word = text.split(" ").reverse().find((w) => w in NUMBERS && !["to", "too", "for"].includes(w));
  return word === undefined ? null : NUMBERS[word];
};

export function matchCommand(sentence, scenarios, current) {
  const text = clean(sentence);
  if (!text) return { type: "none" };
  for (const [pattern, action] of CONTROLS) if (pattern.test(text)) return action;
  // "design ..." always means: a new AI model. It only opens the studio; the user starts it there.
  const design = text.match(/^(?:design|research)(?: (?:a|an|me|new|simulation|model|of|for|about))*(?: (.+))?$/);
  if (design) return { type: "design", text: design[1] ?? "", say: "Opening the design studio" };

  const speed = text.match(/^(?:set )?speed(?: to)? (\S+)(?: times| x)?$/);
  if (speed) {
    const value = Number(speed[1]) || NUMBERS[speed[1]];
    if (value) return { type: "send", command: { cmd: "speed", value }, say: `Speed ${value}` };
  }
  const switching = text.match(/^(?:switch to|open|load|select|choose|go to) (.+)$/);
  if (switching) {
    const wanted = words(switching[1].replace(/\b(simulation|scenario)\b/g, ""));
    const found = wanted.length && scenarios.find((s) => wanted.every((w) => words(s.name).includes(w)));
    if (found) return { type: "scenario", id: found.id, say: `Opening ${found.name}` };
  }
  // live conditions, matched against the words each topic declares
  const condition = text.match(/^(?:add|apply|introduce|trigger|set|increase|disable|fail|break down) (.+)$/);
  if (condition && current && text.split(" ").length <= 8) {
    const said = new Set(words(text));
    const ranked = current.interventions.map((i) => {
      const names = [...new Set(words(`${i.label} ${i.id.replaceAll("_", " ")}`))];
      return { i, hits: names.filter((w) => said.has(w)).length };
    }).sort((a, b) => b.hits - a.hits);
    if (ranked[0]?.hits > 0 && ranked[0].hits > (ranked[1]?.hits ?? 0)) {
      const spec = ranked[0].i;
      const value = numberIn(text) ?? spec.default;
      if (value < spec.low || value > spec.high) return { type: "say", say: `${spec.label} must be between ${spec.low} and ${spec.high}` };
      return { type: "condition", id: spec.id, value, say: `Applying ${spec.label.replace(/ \(.*/, "")} ${value}` };
    }
  }
  if (text.split(" ").length >= 3) return { type: "describe", text: sentence.trim() };
  return { type: "unknown", say: `I did not understand “${text}”. Say “help” for commands.` };
}
