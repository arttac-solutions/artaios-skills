---
name: artaios-agent-builder
description: Design, validate, create, update, version, publish and test Artaios agents over the REST API with only an API key. Covers the agent config shape (system_config with name, architecture, entry_point, agents[] of type react_agent or supervisor, prompt_config, tools, knowledge_bases, llm_config), validation before create, PATCH updates, versions, YAML import, making an agent public with origin_url, and writing system prompts for button-style tasks that answer with one JSON block. Use when asked to create or change an Artaios agent, fix a config validation error, or prepare agents for a page or integration.
---

# Artaios agent builder

An **agent** in Artaios is a stored config (`system_config`) plus access settings. You create it over REST with an API key, test it with a session, and optionally publish it for a browser page. This skill is the config knowledge; `artaios-api` has the HTTP details and the helper script (`artaios-api/scripts/artaios.py`, shown below as `artaios.py`).

Config facts here were checked against the platform's validator (2026-12). The public docs show an older flat shape (`agent_type: llm_agent`, top-level `system_prompt`); **that shape is rejected by the validator**. Do not copy it.

## The loop

1. Design the config (below). Keep it small: one agent unless the user explicitly needs a team.
2. **Validate**: `artaios.py POST /api/v1/agent/validate/ @config.json`. Body is the config itself. Fix every `errors[].message`, re-run until `valid: true`.
3. **Create**: `artaios.py POST /api/v1/agent/ '{"system_config": <config>}'` -> 201 with `id` and `agent_key`. Keep both.
4. **Test**: session from the agent, execute a realistic prompt, check the answer (see "Testing").
5. **Update** when needed: `PATCH /api/v1/agent/{id}/` with the **full** new `system_config` (it becomes a new version; the docs' partial example is wrong, the platform replaces the config).
6. **Publish** only when a browser page must call it: `PATCH` with `is_public: true` and `origin_url` (see "Publishing").

## Config shape

Minimal valid config (validated against the platform's validator):

```json
{
  "name": "Ticket Triage",
  "description": "Classifies one support ticket and summarizes it in one sentence.",
  "architecture": "workflow",
  "entry_point": "triage",
  "agents": [
    {
      "name": "triage",
      "agent_type": "react_agent",
      "description": "Classifies a support ticket.",
      "prompt_config": { "system_prompt": "You classify support tickets ..." }
    }
  ]
}
```

Top level (the config; unknown keys are rejected):

| Field | Notes |
|---|---|
| `name` | Required, at least 3 characters. Becomes the agent name; **unique per owner**. Renaming = changing this on update. |
| `description` | Required. One sentence on what the agent does (not instructions). |
| `architecture` | `workflow` (default; agents run along `edges`, one agent needs none) or `supervisor` (one supervisor hands work to `supervised_agents`, no `edges` allowed). Only these two exist. |
| `entry_point` | Required. Name of the first agent in `agents` (or `START`). |
| `agents` | Required, at least one. |
| `edges` | Only for multi-agent workflows: `{"from": "START", "to": "a"}`, `{"from": "a", "to": "END"}`. A single agent needs none (adding them gives a suggestion to remove them). |
| `platform_defaults` | Switches for built-in capabilities, all default on: `scheduling`, `memory`, `delegation`, `file_operations`, `sandbox`, `tool_calls_from_code` (booleans). |
| `save_messages`, `persistent_state`, `recursion_limit`, `variables`, `memory_config` | Advanced; leave unset. |

Per agent (`agents[]`; unknown keys are rejected):

| Field | Notes |
|---|---|
| `name` | Required, unique in the config; `entry_point`, edges and `supervised_agents` refer to it. |
| `agent_type` | Required. **`react_agent`** (answers in text, can call tools; use this for almost everything) or **`supervisor`** (coordinates `supervised_agents`). `llm_agent` no longer exists. |
| `description` | What the agent does (other agents read it when delegating). |
| `prompt_config.system_prompt` | The instructions (see `references/prompts.md`). Other `prompt_config` keys: `include_history` (true/false/N messages), `include_user_input`, `few_shot_examples` (list of `{"input": "...", "output": "..."}`). |
| `llm_config` | `{"model": "..."}`. **Leave it out** unless the human asks for a model: the agent then runs on the platform default. `temperature` and `api_key` are system-managed; do not set them. |
| `tools` | List of tool names (strings). Default: none. See "Tools". |
| `knowledge_bases` | List of `{"id": "<kb id>", "name": "...", "knowledge_base_type": "milvus"}`; ids come from `GET /api/v1/knowledge-bases/` (verify fields in the schema). Never invent ids. |
| `kb_retrieval_mode` | `tool` (default for react_agent: the agent decides when to search) or `static`. |
| `supervised_agents` | supervisor only: list of agent names. |
| `structured_output`, `variable_assignments` | Pipeline-only advanced features (answer fields, values carried between agents). Do not use for button agents: the answer must stay text with one JSON block (below). Details: `references/structured-output.md`, `references/variables.md`. |
| `sandbox`, `skills` | Computer / skill features; gated by entitlements. Not for public or button agents. |

Full field notes, edges/branches, supervisor example, YAML form: `references/config-reference.md`. The other reference pages are listed under "References" at the end.

## Finding valid values with only an API key

- **Agent types**: `react_agent`, `supervisor` (above). A wrong type is rejected with "not found in registry".
- **Models**: do not set one unless asked. To list the accepted names, validate a config with a deliberately wrong `llm_config.model` (for example `"?"`): the error says `Valid options: ...`. Display names and model names are both accepted.
- **Tools**: the registry listing endpoints need a logged-in session, not an API key, so you cannot enumerate tools. A wrong name gives `Tool '<name>' not found in registry or access denied`; the same error appears for tools your account may not use. Safe approval-free tools verified in the source: `tavily_search` (web search), `tavily_extract` (read pages), `wikipedia_search`. Anything else: ask the human for exact tool names (from the Artaios agent editor) and validate.
- **Knowledge bases**: `GET /api/v1/knowledge-bases/` lists what the key's owner can attach.
- When unsure about any field: fetch `{base}/api/v1/schema/` and read the agent and session schemas.

## Tools, approvals and REST

REST has **no human approval**: a tool that pauses for approval suspends the run with nobody able to resume it. So:

- **Validation does not check this**: a config with a send-mail tool validated as valid in testing. You must choose approval-free tools yourself.
- Use only tools that never pause. Read-only tools (search, read, list, lookup) are fine. Tools that send mail, post messages, create calendar events, delete or pay normally pause by default or always; do not attach them to agents that are called over REST.
- Tool entries may be strings or objects (`{"name": "<tool>", "tool_type": "<tool>", "hitl_config": {...}}`). The platform offers `hitl_config.disable_human_approval: true` to switch off a default pause on tools that declare "default_on" (the public docs recommend this for REST-only integrations); tools declared "mandatory" cannot be ungated. Treat tools that need this as not suitable for a POC.
- Tools that need an outside account (mail, calendar, CRM) also need that account connected by the key owner, which you cannot do over REST.
- Switch off built-in capabilities a button agent does not need: `"platform_defaults": {"scheduling": false, "memory": false, "delegation": false, "file_operations": false, "sandbox": false}`. This removes memory writes, scheduling and delegation tools that could otherwise appear on a public agent.

## Versions

Every create/update/import writes a new version. `GET /agent/{id}/versions/` lists them, `GET /agent/{id}/versions/current/?raw=true` returns the live stored config (use this to read a config before editing it), `GET /agent/{id}/versions/v3/` one version. The agent's `version_number` and `config_hash` are in the agent object.

Sessions pin the version they started with. After an update, **open a new session** to test it.

If the agent response shows `environments_enabled: true`, the owner uses a Test environment: your `PATCH` lands in **Test**, not in the live version, and REST cannot promote it. Test it with `from-agent?...&environment=test` and ask the human to deploy it in the Artaios studio.

## YAML

`POST /api/v1/agent/{id}/import_yaml/` with `{"yaml_content": "<yaml text>"}` replaces the config of an existing agent from YAML (same fields as the JSON). There is no export endpoint: read `versions/current/?raw=true` and dump it to YAML yourself if you need a file.

```bash
python3 artaios.py POST /api/v1/agent/$ID/import_yaml/ @agent.yaml --yaml-field yaml_content
```

## Publishing (only for browser pages)

New agents start private and `is_public` is ignored on create. To let a page call the agent with just its `agent_key`:

```bash
python3 artaios.py PATCH /api/v1/agent/$ID/ '{"is_public": true, "origin_url": "http://localhost:8090,https://demo.example.com"}'
```

- Only the agent's **owner** may set `is_public`/`origin_url`/`external_auth_config`, and only if the company allows sharing; otherwise 403. Tell the human.
- `origin_url`: comma-separated list of full URLs (scheme included), max 500 characters, `null` or `""` clears it. Non-https origins are accepted only for localhost.
- A public agent runs as its owner. Attach only read-only, approval-free tools and knowledge that may be shown to anyone with the page.
- Take an agent offline again with `{"is_public": false}`.

## Testing an agent

```bash
python3 artaios.py GET /api/v1/sessions/from-agent/ -q agent_key=$AGENT_KEY          # -> session_id
echo '{"content":"ticket_id: T-1\nsubject: Cannot log in\nmessage: ..."}' | python3 artaios.py POST /api/v1/runtime/$SID/execute/ -
```

Check: the last `assistant` message exists; it ends with exactly one ```json block; the JSON parses and matches the shape you asked for; no extra code blocks; run time is well under a minute; no tool call stalls. Try 3 to 5 realistic inputs including a messy one. If the answer drifts, tighten the system prompt (not the page prompt) and PATCH again, then test in a **new** session.

## Writing system prompts for button agents

Short rules (full guide and templates in `references/prompts.md`):

- English, role first, then the task instructions, then the output contract.
- Output contract: a short explanation for a human, then **exactly one fenced ```json block** with the shape the caller names; no other code blocks.
- Read and propose only. For anything that would change data elsewhere, return a `proposal` object; never claim to have changed something.
- Do not invent facts; if the input lacks data say so in the explanation and use `null` or an empty list in the JSON.
- No tool that needs approval; no scheduling or draft-and-confirm language.

## Worked example, end to end

`references/worked-example.md` runs the whole loop with the helper script: validate, create, test, update, publish.

## References

Read a page only when the task needs it; each states which facts were checked against the platform and which are unverified.

| File | Read it when |
|---|---|
| `references/config-reference.md` | You need the config shape, the one-agent / team / pipeline examples, YAML form, or what the validator accepts and rejects. Start here. |
| `references/prompts.md` | You write or fix a system prompt, especially for a button agent that answers with one JSON block. |
| `references/worked-example.md` | You want the whole loop (validate, create, test, update, publish) with the helper script. |
| `references/variables.md` | The config declares `variables`, uses `{{ ... }}` templates (`{{ variables.x }}`, `{{ <agent_name>.output.<field> }}`), `variable_assignments`, or the caller must pass values at run time (`inputs` on execute). Also when a placeholder shows up literally or empty in an answer. |
| `references/structured-output.md` | An agent must answer with fixed JSON fields for a later agent or branch (`structured_output`), including allowed types, where the JSON appears in the REST response, and what happens when the structured answer fails. |
| `references/multi-agent.md` | More than one agent: supervisor teams (`supervised_agents`, hand-over), workflows with `edges`, branches (`boolean`/`literal`), loops, `recursion_limit`; has three complete valid example configs and a loop example. |
| `references/semi-deterministic-workflows.md` | Data must flow between agents in fixed steps: a pattern guide combining a workflow, structured output as hand-over contracts and `inputs` variables, with a complete triage example config, the REST call and testing tips. |
| `references/sub-configs.md` | You need field-level detail (type, default, meaning) for `prompt_config`, `llm_config`, `streaming_config`, `tools` and approvals, `knowledge_bases`, `memory_config`, `skills`, `sandbox`, `platform_defaults`. |
