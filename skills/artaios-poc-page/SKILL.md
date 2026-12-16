---
name: artaios-poc-page
description: Build a single-file HTML proof-of-concept page that puts Artaios agents behind buttons (classify, review, draft, extract) and talks to them over the public REST API, structured in five fixed parts so arttac can later turn it into an Artaios app. Use when asked to build, review or hand over a POC or pre-sales demo page for an Artaios agent use case, an "agent behind a button" page, or when porting such a page. Ships a working template (assets/poc-template.html) and a checker script.
---

# Artaios POC page

You build **one HTML file** (inline CSS and JS, no build step, no CDN) that shows a business use case where **agentic abilities sit behind buttons**: the user clicks "Check contract", "Draft reply", "Classify ticket" and an Artaios agent does the work. The page talks to Artaios agents over the REST API.

It is a proof of concept. If it works, arttac turns it into an Artaios app (signed in with the user's Artaios account, hosted by Artaios, assistant embedded). **Follow the structure below exactly**, so the port replaces one module and keeps everything else.

Related skills: `artaios-agent-builder` (create the agents the buttons call, including their system prompts), `artaios-api` (endpoint details, errors, public-agent rules).

## Workflow

1. Agree the use case and list the buttons (actions). One agent role per kind of work.
2. Create the agents with `artaios-agent-builder`: one JSON-answering, approval-free, read/propose-only agent per role; make them public with the page's origin.
3. Copy `assets/poc-template.html` to `index.html`, replace use case, `SAMPLE_DATA`, `ACTIONS`, fixtures. Keep the five parts.
4. Run it in `demoMode` first (no network), then put the agents' `agent_key` values into `CONFIG` and set `demoMode: false`.
5. Serve it: `python3 -m http.server 8090`, open `http://localhost:8090`. Register `http://localhost:8090` on each agent's `origin_url`.
6. Run `python3 scripts/check_page.py index.html` (from this skill) and fix every finding.
7. Write the handover files (see `references/handover.md`).

## How the page calls Artaios (public agent over REST)

Use a **public agent**. The agent owner sets the agent public and adds the page's origin to its allowed origin URLs. The page authenticates with the agent's `agent_key` in the query string. **No API key in the page, ever.**

- Base URL `https://api.artaios.ai` (a `CONFIG` value).
- The browser sends an `Origin` the agent allows. Serve over `http://localhost:<port>` during development and register that origin on the agent. `file://` does **not** work (origin `null`). Any non-localhost origin must be `https`.
- If a use case needs a non-public agent, stop and say so: arttac adds a small server-side proxy then. Never put an `x-api-key` into the page.
- A public agent runs as its **owner**. Only give it read-only, approval-free tools and knowledge that may be shown to anyone who can open the page.

Two calls (details and failure modes in `references/rules.md` and the `artaios-api` skill):

```http
GET  {BASE}/api/v1/sessions/from-agent/?agent_key={KEY}
-> 201 { "success": true, "session_id": "...", "agent_id": "...", "agent_name": "..." }

POST {BASE}/api/v1/runtime/{session_id}/execute/?agent_key={KEY}
Content-Type: application/json
{ "content": "...the prompt..." }
-> 200 { "id": "...", "status": "completed", "messages": [ { "role": "assistant", "content": "..." } ] }
```

- `execute` runs the agent to completion; it does not stream. A run can take 5 to 60 seconds (the server gives up after about 120 s by default): show a busy state on the clicked button, disable it while running, allow only one run per session at a time.
- The answer is the **last message with `role: "assistant"`**. There is no `response.content` field.
- **No approvals over REST.** An agent tool that pauses for human approval will not work. Writes to other systems are not part of this POC.
- Errors come as `{ "error": { "type", "message" } }` or `{ "detail": "..." }` with HTTP 4xx/5xx. Show the message. 401/403 usually means a wrong key, a non-public agent or an origin not on the agent's list.
- `GET .../runtime/{id}/messages/` and `/status/` need an API key; they are **not** available to a public page. Keep the conversation in the page if you need it.

## The five parts, in this order

Keep them as separate, clearly commented `<script>` sections (or inlined ES modules):

1. **CONFIG**: one object, nothing else.
   ```js
   const CONFIG = {
     baseUrl: "https://api.artaios.ai",
     agents: { reviewer: { key: "AGENT_KEY_HERE" }, writer: { key: "AGENT_KEY_HERE" } },  // one entry per role
     demoMode: false      // true = answers come from DEMO_FIXTURES, no network
   };
   ```
2. **ARTAIOS CLIENT**: the only code that makes network calls. Exactly this interface:
   ```js
   // runAgent(role, input, { sessionKey, inputs }) -> Promise<{ text, data, raw }>
   //   role:  a key of CONFIG.agents
   //   input: a string (the prompt), built by an action
   //   sessionKey: reuse one Artaios session per (role, sessionKey); default = one per role
   //   inputs: optional values for the agent's variables, sent as `inputs` on execute
   //   text:  the last assistant message
   //   data:  the answer parsed as JSON (whole answer, else last ```json block), or null
   //   raw:   the full response, for debugging
   ```
   It creates the session lazily (`from-agent`), caches the session id in memory, runs `execute`, extracts the answer, parses the JSON, and throws an `Error` with a readable message on failure. With `demoMode` it returns entries from `DEMO_FIXTURES` instead. **Nothing else in the page calls `fetch`.** When the page becomes an Artaios app, this module alone is replaced. (The template passes one extra, demo-only option, `fixture`, to pick the fixture; real mode ignores it.)
3. **ACTIONS**: every agentic ability as data; every button is one entry.
   ```js
   const ACTIONS = [{
     id: "check_contract",          // snake_case, stable: becomes an app function later
     label: "Check contract",
     description: "Finds risky clauses and rates them.",   // one sentence
     agent: "reviewer",             // a role from CONFIG.agents
     input: (state) => `...prompt built only from state...`,
     // inputs: (state) => ({ tone: state.settings.tone }),   // optional: values for the agent's variables
     output: { risks: [{ clause: "string", severity: "low|medium|high", reason: "string" }], summary: "string" },
     apply: (state, data) => ({ ...state, risks: data.risks, summary: data.summary })
   }];
   ```
   - `input` reads only from `state` and returns the prompt. It includes the instruction to answer with the JSON block and states the `output` shape.
   - `inputs` (optional) returns values for variables the agent declares; the system prompt reads them as `{{ variables.name }}` (`artaios-agent-builder/references/variables.md`). Use it for settings the user picks on the page.
   - `apply` is a pure function: old state + agent data -> new state. No DOM, no fetch.
   - One generic runner executes any action: `state = action.apply(state, (await runAgent(action.agent, action.input(state), { inputs: action.inputs?.(state) })).data)`, then re-renders. Buttons are rendered from `ACTIONS`, not hand-written.
4. **STATE**: one plain JSON object holding everything the page shows (business records, action results, selection). Sample data lives in `SAMPLE_DATA` and is loaded into `state` at start. No data hidden in the DOM. `localStorage` under one key is allowed; the page must work without it.
5. **VIEW**: `render(state)` draws the whole page from `state`. Event handlers only change `state` (directly for user edits, through an action for agent work) and call `render`.

Why: in the Artaios app CONFIG becomes app settings, the client becomes the signed-in Artaios connection, every ACTION becomes an app function the Artaios assistant can also call, STATE becomes the app's database, and the VIEW is reused as is. See `references/porting.md`.

## Rules for the code

- One HTML file, everything inline. **No CDN scripts, fonts or images** (the hosting builds and runs offline). System font stack.
- Vanilla JS (ES2020+) or, if you must, one framework inline. No build tools.
- Styling through **CSS variables** declared once in `:root` and used everywhere: `--bg, --surface, --text, --muted, --primary, --primary-contrast, --border, --success, --danger, --radius`. Calm, light, enterprise look; one accent colour (`--primary`). The port maps these to the Artaios theme.
- Accessible basics: real `<button>`s, labels on inputs, visible focus, works at 400 px width.
- No `alert`/`confirm`/`prompt`; build dialogs into the page.
- Escape every text that comes from the agent or from data before it goes into HTML (`textContent`, or an `escape()` helper). Agent answers are untrusted text, never markup. (The template never uses `innerHTML`.)
- Never log or display keys. Keep the agent keys only in `CONFIG`.

## How agents answer (machine-readable)

Each action's prompt ends with an instruction like this, filled with its `output` shape:

> Answer with a short explanation for a human, then exactly one JSON block in a fenced code block marked `json` with this shape: `{...}`. No other code blocks.

Optional: an agent that only returns data may use **structured output** instead (`artaios-agent-builder`, `references/structured-output.md`). Its whole answer is then the bare JSON object, with no explanation and no fenced block. A failed structured answer ends the run in an error, so test the agent once before you build on it. The text-plus-JSON-block answer stays the default.

**One button, several steps:** a button may call one agent that runs a fixed multi-step workflow inside (extract, classify, branch, draft), with typed hand-overs and parameters passed as `inputs`. The page still uses one agent key and one execute call; see `artaios-agent-builder`, `references/semi-deterministic-workflows.md`.

The client accepts both forms: it first tries `JSON.parse` on the whole answer; if that fails, it takes the **last** ```` ```json ```` block and parses that. It returns the result as `data`. If both fail, return `data: null` and show the `text` plus "The agent's answer could not be read" next to the button, with a Retry. **Do not repair JSON with regexes.**

Put the agent's role and rules into the **agent's system prompt in Artaios**, not into every page prompt. The page prompt carries only the task and the data for this click. Note each agent's system prompt and settings in the handover.

## Propose, then apply (no hidden writes)

Agents in this POC **read and propose**; they change nothing outside the page.
- An action that would change something (send a mail, update a record) returns a **proposal** in its JSON: `{ "proposal": { "what": "...", "changes": [ ... ] } }`.
- The page shows the proposal with **Apply** and **Discard**. Only Apply changes `state`; write only whitelisted fields and values whatever the agent proposed.
- In the Artaios app, Apply becomes a confirmed write (an approval card) executed as the signed-in user. Keeping the split now makes the port mechanical.

## Demo mode

`demoMode: true` runs the whole flow without network: `DEMO_FIXTURES` has an entry for every action (a string containing a ```json block, or a function of the prompt). Fixtures go through the same JSON parsing as real answers, so demo mode exercises the unreadable-answer path too. Keep `demoMode: true` as the committed default so the page always opens and shows the flow.

## Handover package (what you deliver)

1. `index.html`, the page.
2. `ACTIONS.md`: table of every action: id, label, description, agent role, input data, output JSON shape, whether it proposes a change.
3. `AGENTS.md`: per agent role: name in Artaios, system prompt, model, tools (none requiring approval), knowledge bases, allowed origin(s). **No agent keys or API keys.**
4. `SAMPLE_DATA` inside the page is **invented**, never real customer or personal data.
5. A short `README.md`: the use case in three sentences, how to run locally (`python3 -m http.server 8090`, open `http://localhost:8090`), what works and what is faked (`demoMode`).

Templates: `references/handover.md`.

## Checklist before you hand over

- [ ] Only the ARTAIOS CLIENT section calls `fetch`; it exposes `runAgent(role, input, opts)`.
- [ ] Every button comes from `ACTIONS`; every action has `id`, `label`, `description`, `agent`, `input`, `output`, `apply`.
- [ ] `apply` functions are pure; `render(state)` draws everything.
- [ ] No API key in the page; agent keys only in `CONFIG`; the page runs from `http://localhost`, not `file://`.
- [ ] Busy state per button, one run at a time per session, readable errors, Retry on unreadable answers.
- [ ] Agent answers are escaped before display.
- [ ] Changes outside the page only as proposals with Apply/Discard.
- [ ] `demoMode: true` runs the whole flow without network (fixtures for every action).
- [ ] No CDN assets; styling only through the CSS variables listed above.
- [ ] Handover files complete, no secrets in them.
- [ ] `python3 scripts/check_page.py index.html` reports no failures.
