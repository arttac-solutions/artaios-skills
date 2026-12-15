# Handover templates

Deliver these next to `index.html`. No agent keys, no API keys, no real customer data.

## ACTIONS.md

```markdown
# Actions

| id | label | description | agent role | input (state data used) | output JSON shape | proposes a change |
|---|---|---|---|---|---|---|
| classify_ticket | Classify ticket | Sets category and priority and summarizes the selected ticket. | triage | selected ticket: id, subject, customer, body | `{category, priority, summary}` | no |
| draft_reply | Draft reply | Proposes a reply text and a status change. | writer | selected ticket: id, subject, body | `{proposal: {what, changes[{ticket_id, field, value}]}}` | yes (Apply / Discard) |
```

One row per entry of `ACTIONS`, in the same order. The `id` is what becomes the app function name later.

## AGENTS.md

```markdown
# Agents

## triage
- Name in Artaios: Ticket Triage
- Role in CONFIG.agents: `triage`
- Model: default (or the model name you set)
- Tools: none
- Knowledge bases: none
- Platform defaults switched off: scheduling, memory, delegation, file_operations, sandbox
- Allowed origin(s): http://localhost:8090
- System prompt:

  ```text
  <the full system prompt, verbatim>
  ```
```

Repeat per role. State the agent's `is_public` setting. Leave out the `agent_key`.

## README.md

```markdown
# <Use case name> - Artaios POC

<Three sentences: who uses it, what the buttons do, what value it shows.>

## Run locally
python3 -m http.server 8090
open http://localhost:8090

## What works and what is faked
- demoMode (default): all answers come from DEMO_FIXTURES, no network.
- Live: set demoMode to false and the agents' agent_key values in CONFIG; the origin
  http://localhost:8090 must be registered on each (public) agent.
- Nothing is written outside the page; changes are proposals you Apply or Discard.
```
