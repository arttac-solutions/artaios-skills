# Config reference

Source of truth: the platform's config models (`SystemConfig`, `BaseAgentConfig`, `ReActAgentConfig`, `SupervisorAgentConfig`, `PromptConfig`, `LLMConfig`, `ToolConfig`, `HITLConfig`, edge models) and the agent-building guide the in-product builder agent uses. Models forbid unknown keys, so a typo is an error, not ignored.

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

Only when fixed step order or a branch is required. A step's text answer can be read by later steps as `{{ step_name.output.field }}` when the step declares `structured_output`.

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

Notes: `structured_output` types are `str`, `int`, `float`, `bool`, `list[str]`, `dict` (no enums); with it the agent's whole answer is that JSON. Quote the routing keys `"yes"`/`"no"`. Conditions are plain-English questions for a model, not code. A literal branch uses `condition_type: literal` with `possible_outputs`. The in-product builder refuses answer fields on single agents and teams; the REST validator behaviour for that case was not tested.

## Field details

**SystemConfig**: `name` (3+ chars), `description`, `architecture`, `entry_point`, `agents`, `edges`, `variables`, `save_messages` (default true), `persistent_state` (default true), `recursion_limit` (bounded integer; leave the default), `memory_config`, `platform_defaults`.

**Agent (react_agent)**: `name`, `agent_type`, `description`, `prompt_config`, `llm_config`, `tools`, `knowledge_bases`, `kb_retrieval_mode` (`tool`|`static`), `max_iterations`, `streaming_config`, `structured_output`, `variable_assignments`, `dependencies`, `outputs`, `skills`, `skills_scope`, `sandbox`, `memory_config`, `metadata`. Prefer to set only `name`, `agent_type`, `description`, `prompt_config`, and when needed `tools` / `knowledge_bases`.

**prompt_config**: `system_prompt` (string), `few_shot_examples` (list of `{input, output}`, both required), `include_history` (`true`, `false` or a positive integer: the last N messages), `include_user_input`, `include_media_in_history`, `include_internal_messages`. For a button agent that gets one self-contained prompt per click, `include_history: false` keeps runs independent in a reused session; the page client reuses a session per (role, sessionKey), so decide deliberately.

**llm_config**: `model` (name or display name from the accepted list), `temperature` (system-managed), `max_tokens`, `api_key` (never set). Unknown model names are rejected with the list of valid options.

**tools[]**: a tool name string, or `{"name", "tool_type", "enabled", "config", "hitl_config"}`. `hitl_config`: `requires_human_approval` (opt in to a pause), `disable_human_approval` (opt out where the tool allows it), `confirmation_prompt`. `mandate_human_approval` is admin-controlled.

**knowledge_bases[]**: `{"name": "...", "knowledge_base_type": "milvus", "id": "<kb id>", "enabled": true, "config": {"top_k": 10, ...}, "description": "..."}`. Keep file names and URLs out of prompts; describe the need generically.

**Edges**: static `{"from": "A", "to": "B"}` (`from`/`to` are the JSON keys; `START` and `END` are the graph ends); dynamic (branch) with `from`, `condition`, `condition_type` (`boolean`|`literal`), `routing` or `possible_outputs`.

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
