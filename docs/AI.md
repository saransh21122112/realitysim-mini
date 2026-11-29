# AI-designed simulations

Describe any topic. An AI researches inputs, proposes a **recipe**, the app validates and test-runs it, and **you
review every input before it can run**. Approved models get experiments, tuning, what-if branches, the 3D view
(as live gauges and curves; no map), voice and typed commands, like built-in topics.

## What you can and cannot trust
- **cited**: the web address was really returned by a search or page read during the design. The app does **not**
  check that the page says what the AI claims. Open the link. Citations to pages never retrieved are removed.
- **estimate**: the AI's own judgement. Expect these for many inputs, often the ones that matter most.
- The model's **structure** is the AI's choice and is not validated against real outcomes. "Converged" means the
  statistics are stable, not that the model is right. For decisions that matter, compare it with your own data.
- Do not use it for medical, safety, legal or financial decisions without expert review.

## The Computer (chat by text or voice)
Short commands ("pause", "run experiments", "add rush orders 20") are matched by local rules: instant, free,
and giving the command is your approval. Anything else goes to the AI with the current topic, inputs, live state
and the latest stored experiment results. It can answer, ask a question, or propose actions.

- **Immediately:** play, pause, step, replay, speed, timeline jumps, reset view, open panels or analysis, theme.
- **Only after you confirm:** everything else, including changing inputs or live conditions, switching topic or
  strategy, resetting the simulation, running experiments and opening the design studio with its description.

The immediate list is in `frontend/src/lib/actions.js`; any type not on it waits. The AI's reply has no field that
could mark an action approved, and the server drops values outside the topic's limits. Chat turns get **no web
access or other tools**. Proposals are dropped if the topic changes. The conversation is kept only in the open
page. Its explanations are the AI's interpretation and can be wrong, including numbers: check them against the
full analysis.

## Connections (`config/llm.json`)
Copy `config/llm.example.json` to `config/llm.json` and set `"provider"` (or set `LLM_PROVIDER`).
Keys are read from environment variables, never from the file.

| Provider | Needs | Web research | Tested live |
|---|---|---|---|
| `claude_code` (default) | `claude` installed and signed in | yes | **yes** |
| `claude_api` | `uv pip install anthropic`, `ANTHROPIC_API_KEY` | yes | no |
| `openai`, `gemini`, `grok`, `local` | a model name, and a key (except local) | **no**: every input is an estimate | no |

`claude_code` uses your own Claude sign-in and plan limits. It is meant for your personal local proof of concept.
If other people will use the app, switch to an API key and check the provider's terms.

## Safety
- A recipe is data. Formulas are parsed into a syntax tree and only an allowlist (numbers, recipe names,
  arithmetic, comparisons, a few maths functions) is compiled. Attribute access, indexing, strings,
  comprehensions and other calls are rejected.
- Claude Code runs in restricted and safe mode: **web search only**, no shell, files, MCP servers, plugins,
  memory or settings, in an empty temporary folder, with other permission requests denied.
- `allow_page_fetch` (default off) also lets it read whole pages. That fetch runs on your machine, so a hostile
  page could try to make it request local addresses. Turn it on only if you accept that.
- Web pages can still mislead the AI into wrong values or wrong structure. Review is the safeguard.
- Your description is sent to the AI provider. Do not include private data.
- Drafts cannot run. Only the approve button saves a model (to `data/recipes/`, never overwritten).

## Not built yet: AI-written Python
Some systems do not fit a recipe (individual agents, complex routing, history-dependent rules). Running AI-written
Python is planned as a second mode, and will be added only with a sandbox that is shown to block network and file
access. Nothing in the current app executes AI-written code.
