# Structured output (answer fields)

An agent normally answers in free text. With `structured_output` it answers with a JSON object whose fields you declare, so a later agent, a branch condition or a variable can read single values.

Source paths are relative to the platform's `backend/` folder. **Checked** = run against the real config models or schema code (throwaway script, no LLM calls). Everything else is from reading the code; **unverified** marks what could not be confirmed.

Use it only in a multi-agent `workflow` where something reads the fields. For a single agent, or for a button agent that must return "a short explanation plus one JSON block", use a text answer and describe the JSON in the system prompt (see `references/prompts.md`): structured output replaces the whole answer by the bare JSON object. (The POC page client in `artaios-poc-page` accepts both forms, so a button agent may use structured output when it needs no explanation text.)

## 1. Config format

An agent field (`codebase/amas/framework/agents/llm_agent.py` `LLMAgentConfig.structured_output`; model `codebase/amas/framework/execution_layer/types/config_types.py` `StructuredOutput`):

```json
"structured_output": {
  "schema": {
    "is_complaint": {"type": "bool", "description": "Whether the message is a complaint."},
    "summary":      {"type": "str",  "description": "The message in one sentence."},
    "topics":       {"type": "list[str]", "description": "Up to three topics."}
  }
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `schema` | object, field name -> `{type, description?}` | `{}` | The fields. `schema_def` is accepted as an alias (`populate_by_name`). |
| `enabled` | bool | `true` | `false` keeps the block in the config but the agent answers in text. |

A field definition has only `type` (required) and `description` (optional); any other key is rejected (**checked**: `Unknown field 'structured_output.schema.required'`). The description is passed to the model, so write it as an instruction.

Field names are what you reference later as `{{ <agent_name>.output.<field> }}`. Use plain identifiers (letters, digits, `_`); the template resolver only follows identifier-like names (`codebase/amas/framework/agents/prompts/substitute_prompt_variables.py` `output_reference`).

## 2. Allowed types

Type strings are parsed by `codebase/amas/framework/structured_output/type_parser.py` `TypeParser` (Python-style notation, no `eval`) and mapped to the model-facing schema by `codebase/amas/framework/structured_output/schema_manager.py` `SchemaManager._python_type_to_type_builder`. **Checked** with `SchemaManager.validate_schema_notation`:

| Accepted | Rejected |
|---|---|
| `str`, `int`, `float`, `bool` | `string`, `integer`, `date`, `tuple[...]` |
| `list`, `list[str]`, `list[int]`, `list[list[str]]`, `list[dict]`, `list[dict[str, str]]` | `str[]`, `int[]` (suffix notation), `float[0.0:1.0]` (ranges) |
| `dict`, `dict[str, int]` | `enum[a,b]`, `Literal['a','b']` (no enums) |
| `Optional[str]`, `str \| None`, `int \| float` | |
| `any` (treated as a string) | |

Notes:

- Nested objects are not a type. Model an object as `dict` (or `dict[str, str]`) or flatten it into several fields.
- The error text of the variables validator suggests `str[]` and `int[]`; the parser does not accept them. Use `list[str]`.
- To get a choice (`billing | technical | other`), declare a `str` and spell the allowed values in the field `description`. A branch can then route on it with a `literal` edge (see `references/multi-agent.md`).
- Every field is made optional on the model side regardless of its type (`SchemaManager.create_schema_from_notation`), so any field can come back `null` even when declared `str`. Downstream, a `null` field in a template renders as an empty string, and a `null` assigned to a non-nullable variable is ignored (see `references/variables.md`).
- A schema consisting of exactly one field named `__root__` means "the whole answer is this one value" (for example a bare JSON list, `{"__root__": {"type": "list[str]"}}`). It must be the only key. It passes validation and is implemented in the schema code; not exercised end to end here (**unverified**).

## 3. What the validator enforces, and what it does not

REST `POST /api/v1/agent/validate/` runs `ConfigValidator` (`codebase/amas/framework/execution_layer/config/validator.py`). **Checked**:

| Case | Result |
|---|---|
| Unknown key inside `structured_output` or a field | error |
| `variable_assignments` source `<agent_name>.output.<field>` where that agent has no `structured_output`, or the field is not in its schema | error |
| Type string such as `enum[a,b]` or `str[]` | error on save (use only the types listed in section 2) |
| Empty `schema` (`{}`) | **valid** |
| `{{ <agent_name>.output.<field> }}` in a prompt or condition naming an agent or field that does not exist | **valid** |
| `structured_output` on a `supervisor` agent | **valid**, but has no effect (section 6) |

So a bad type or empty schema is discovered only when the agent runs: the run raises `Invalid schema: ...` inside the structured-output step (`llm_agent.py` `_produce_structured_output_body`) and, for a ReAct agent, falls back as described in section 5. **Test every agent with structured output with a real execute call** and check that the JSON came back.

The in-product builder is stricter (it refuses fields that nothing reads and conditions that hold code: `codebase/amas/framework/tools/agent_config_builder/advanced_checks.py`); those checks are not part of the REST path.

## 4. What the answer looks like over REST

Where the result appears in the execute response (`POST /api/v1/runtime/{id}/execute/`, see `artaios-api`):

- It is an ordinary assistant message in `messages`. Its `content` is the JSON object **as a string**, pretty-printed with 2-space indent (`json.dumps(..., indent=2, ensure_ascii=False)` in `_produce_structured_output_body`). Parse it with `json.loads`.
- Each message carries `agent_name`, so with several agents you can pick the one you want. The platform's final answer is just the last assistant message; if the last agent is the structured one, that is the JSON.
- There is no separate `structured_output` field in the REST response. The message `metadata.structured_output` flag set by the agent is **not** present on messages the HTTP endpoint assembles from stream events (`codebase/amas/views/api/v1/session_runtime_view.py` `extract_messages_from_events` builds `metadata` from thinking and finish reason only). Do not rely on it; identify the message by `agent_name` and by parsing.
- To keep an intermediate agent's JSON out of the response set `"streaming_config": {"show_output_to_user": false}` on that agent. The message then goes to the hidden (internal) history and its event is not published to the session stream (`codebase/amas/framework/execution_layer/system/distributed_streaming_callback.py` `emit_event`). The fields stay readable by later steps. By reading the code; not run against a live execute (**unverified** on REST).
- Because the model writes the object, validate it in your client: check keys and types, and treat `null`s as missing.

## 5. How it is produced (and how it fails)

For a `react_agent` (the only agent type besides `supervisor`; `codebase/amas/framework/agents/react_agent.py`):

1. The agent runs its normal loop first: reasoning and tool calls, producing text turns. `structured_output` does not change that loop, so tools work as usual.
2. At the end of the agent's turn (`end_node`), a **second model call** turns the conversation (including all tool results) into the JSON object. It uses the agent's `llm_config.model`, or the platform default, through a schema-constrained call (`SchemaManager.generate_structured_output`).
3. The object is stored in the shared run state under the key `<agent name>.output`, appended to the conversation as an assistant message with the JSON text, and then `variable_assignments` of that agent run.

Consequences:

- One extra model call per structured agent and turn.
- The free-text turn before the JSON call is also produced. By reading, nothing suppresses it, so with several `messages` the response can contain the agent's text followed by its JSON message. Take the last assistant message of that agent (or hide the agent, section 4).
- The JSON is emitted to streaming clients as **one** text chunk at the end of the turn, not token by token (`TextMessageStart`/`Content`/`End` with the full JSON as one delta).
- **Failure is silent.** If the second call raises (bad schema, provider error), `end_node` logs it and returns the state without a structured output (`react_agent.py` `end_node`, `except Exception`). The run continues: the response contains the free-text answer, `{{ <agent_name>.output.<field> }}` later renders as an empty string, and an assignment `<agent_name>.output.<field>` logs "No structured output found" and keeps the old value. Budget refusals (`LLMCallRefused`) end the run as an error instead.
- The context for the JSON call also lists earlier agents' structured outputs as "Previous Agent Outputs", so a later structured agent sees them without a template.

## 6. Interaction with multi-agent setups

- In a `workflow` the object is stored in the state shared by all agents of the run. A downstream agent reads it with `{{ <agent_name>.output.<field> }}` in its `system_prompt` or in an edge `condition`, or an agent copies it into a variable with `variable_assignments` (`references/variables.md`). The producer must run **before** the reader (upstream in the edges), else the value is empty.
- In a `supervisor` team the field is accepted on the supervisor agent (it inherits `LLMAgentConfig`) but ignored: `SupervisorAgent._create_composed_agent` builds the internal routing and evaluation agents without it (`codebase/amas/framework/agents/supervisor_agent.py`). Supervised workers (`react_agent`) can have structured output; the supervisor's own prompt cannot read it (see `references/variables.md`, section 6). Prefer a workflow when you need machine-readable results from several roles.
- Branch conditions do not read the JSON programmatically: the condition text is rendered with the fields substituted and a model answers it (`references/multi-agent.md`).

## 7. Example

A two-agent workflow where the second agent reads the first one's fields is in `references/multi-agent.md` (example 2) and validates against the real models.
