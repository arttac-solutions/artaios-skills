# Config reference

Source of truth: the platform's config models (`SystemConfig`, `BaseAgentConfig`, `ReActAgentConfig`, `SupervisorAgentConfig`, `PromptConfig`, `LLMConfig`, `ToolConfig`, `HITLConfig`, edge models) and the agent-building guide the in-product builder agent uses. Models forbid unknown keys, so a typo is an error, not ignored.

Detail pages (read them when the config goes beyond one agent): `variables.md` (variables, `{{ }}` templates, `inputs`), `structured-output.md` (answer fields), `multi-agent.md` (teams, graphs, branches, examples), `sub-configs.md` (field table for tools, knowledge, memory, streaming, sandbox, skills).

## One agent (what you need 95% of the time)

```yaml
name: Ticket Triage
description: Classifies one support ticket and summarizes it in one sentence.
architecture: workflow
entry_point: triage
platform_defaults: {scheduling: false, memory: false, delegation: false, file_operations: false, sandbox: false}
agents:
  - name: triage
    agent_type: react_agent
    description: Classifies a support ticket.
    prompt_config:
      system_prompt: |
        You classify support tickets ...
```

Send it as JSON in the API (`system_config`), or as YAML text through `import_yaml`.

## Team (supervisor)

Only when the human explicitly asks for separate specialist roles. No `edges`.

```yaml
name: Research Team
description: Researches a topic and writes a summary.
architecture: supervisor
entry_point: coordinator
agents:
  - name: coordinator
    agent_type: supervisor
    description: Hands each request to the right agent.
    prompt_config: {system_prompt: "You coordinate a researcher and a writer ..."}
    supervised_agents: [researcher, writer]
  - name: researcher
    agent_type: react_agent
    description: Finds the facts.
    prompt_config: {system_prompt: "You research ..."}
  - name: writer
    agent_type: react_agent
    description: Writes the answer.
    prompt_config: {system_prompt: "You write ..."}
```

## Fixed pipeline with a branch (advanced)

Only when fixed step order or a branch is required. A later step reads a field of an earlier step as `{{ step_name.output.field }}` when that step declares `structured_output` (more in `multi-agent.md`).

```yaml
architecture: workflow
entry_point: classifier
agents:
  - name: classifier
    agent_type: react_agent
    description: Says whether the message is a complaint.
    prompt_config: {system_prompt: "Read the message. Decide whether it is a complaint and summarise it in one sentence."}
    structured_output:
      schema:
        is_complaint: {type: bool, description: "Whether the message is a complaint."}
        summary: {type: str, description: "The message in one sentence."}
  - name: complaint_handler
    agent_type: react_agent
    description: Drafts an apology.
    prompt_config: {system_prompt: "Draft an apology for this complaint: {{ classifier.output.summary }}"}
  - name: replier
    agent_type: react_agent
    description: Drafts a short reply.
    prompt_config: {system_prompt: "Draft a short, friendly reply to this message: {{ classifier.output.summary }}"}
edges:
  - {from: START, to: classifier}
  - from: classifier
    condition_type: boolean
    condition: "The classifier found is_complaint = {{ classifier.output.is_complaint }}. Answer yes when it is a complaint, otherwise no."
    routing: {"yes": complaint_handler, "no": replier}
  - {from: complaint_handler, to: END}
  - {from: replier, to: END}
```

Notes: details and more examples are in `multi-agent.md` (graphs, branches, supervisor teams), `structured-output.md` (answer fields, allowed types, how the JSON comes back) and `variables.md` (`variables`, `{{ ... }}` templates, passing values with `inputs`). Short version: branch conditions are always decided by a model, never evaluated as code; quote the routing keys `"yes"`/`"no"` in YAML; a step can read `{{ step.output.field }}` only from steps that ran before it. The in-product builder refuses answer fields on single agents and teams; the REST validator does not, so decide deliberately.

## Field details

Every field below, one line each, with defaults and source references, is in `sub-configs.md`. The short version:

**SystemConfig**: `name` (3+ chars), `description`, `architecture` (`workflow` or `supervisor`; the other enum values pass validation but do not run), `entry_point`, `agents`, `edges`, `variables` (`variables.md`), `save_messages` (default true), `persistent_state` (default true), `recursion_limit` (10 to 200, default 50; leave it unless a loop needs more), `memory_config`, `platform_defaults`.

**Agent (react_agent)**: `name`, `agent_type`, `description`, `prompt_config`, `llm_config`, `tools`, `knowledge_bases`, `kb_retrieval_mode` (`tool`|`static`), `max_iterations`, `streaming_config`, `structured_output` (`structured-output.md`), `variable_assignments` (`variables.md`), `skills`, `skills_scope`, `sandbox`, `memory_config`, `metadata`. `dependencies` and `outputs` are accepted but the runtime ignores them. Prefer to set only `name`, `agent_type`, `description`, `prompt_config`, and when needed `tools` / `knowledge_bases`.

**prompt_config**: `system_prompt` (the only place templates work besides edge conditions), `few_shot_examples` (`{input, output}`), `include_history` (`true`, `false` or a positive integer), `include_user_input`, `include_media_in_history`, `include_internal_messages`. For a button agent that gets one self-contained prompt per click, `include_history: false` keeps runs independent in a reused session; the page client reuses a session per (role, sessionKey), so decide deliberately.

**llm_config**: `model` (name or display name from the accepted list), `temperature` (system-managed), `max_tokens`, `api_key` (never set). Unknown model names are rejected with the list of valid options.

**tools[]**: a tool name string, or `{"name", "tool_type", "enabled", "config", "hitl_config"}`; approvals are in `sub-configs.md` and in `SKILL.md`.

**knowledge_bases[]**: `{"name": "...", "knowledge_base_type": "milvus", "id": "<kb id>", "enabled": true, "config": {"top_k": 10, ...}, "description": "..."}`. Keep file names and URLs out of prompts; describe the need generically.

**Edges**: static `{"from": "A", "to": "B"}` (`from`/`to` are the JSON keys; `START` and `END` are the graph ends); branch with `from`, `condition`, `condition_type` (`boolean`|`literal`), `routing` or `possible_outputs` (see `multi-agent.md`).

## Validator behaviour observed

| Input | Result |
|---|---|
| Minimal single agent (above) | valid, no warnings |
| Same plus `START -> a -> END` edges | valid, suggestion "Single agent workflow doesn't need edges" |
| `llm_config.model: "nope-1"` | error `Invalid value ... 'nope-1'  Valid options: ...` |
| `agent_type: llm_agent` | error `agent_type 'llm_agent' not found in registry.` |
| Flat docs-style config (`system_prompt` at top level, no `agents`) | errors: `description`, `agents`, `entry_point` required |
| Missing `description` | error `Required field 'description' is missing` |
| `tools: ["outlook_send_email"]` (a tool that pauses for approval) | valid: validation does not check approval behaviour |
| Tool object without `name`: `{"tool_type": "tavily_search"}` | valid |
| Unknown key on an agent (`extra_field`) | error `Unknown field 'extra_field' in agent 'triage'` |
| `tools: ["no_such_tool"]` | error `Tool 'no_such_tool' not found in registry or access denied` |
| `structured_output` type `enum[a,b]` or `str[]` | valid (types are parsed only when the agent runs; see `structured-output.md`) |
| `{{ ghost.output.x }}` naming no agent, or `{{ variables.nope }}` | valid (a typo gives an empty value or a literal placeholder at run time) |
| `architecture: routing` (also `orchestration`, `collaboration`) | valid, but the run fails: only `workflow` and `supervisor` execute |
| `variable_assignments` naming an undeclared variable or a missing structured field | error |
| Variable named `history`, `user_input`, `full_history`, `prompts` or `variables` | error (reserved) |
| `supervisor` agent with `edges`, or in a `workflow` | error |
