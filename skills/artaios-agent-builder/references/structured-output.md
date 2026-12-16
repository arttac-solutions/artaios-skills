# Structured output (answer fields)

An agent normally answers in free text. With `structured_output` it answers with a JSON object whose fields you declare, so a later agent, a branch condition or a variable can read single values.

**Checked** marks behaviour confirmed against the platform's config validation; **unverified** marks what could not be confirmed.

Use it only in a multi-agent `workflow` where something reads the fields. For a single agent, or for a button agent that must return "a short explanation plus one JSON block", use a text answer and describe the JSON in the system prompt (see `references/prompts.md`): structured output replaces the whole answer by the bare JSON object. (The POC page client in `artaios-poc-page` accepts both forms, so a button agent may use structured output when it needs no explanation text.)

## 1. Config format

An agent field:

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

Field names are what you reference later as `{{ <agent_name>.output.<field> }}`. Use plain identifiers (letters, digits, `_`); the template resolver only follows identifier-like names.

## 2. Allowed types

Type strings use Python-style notation. **Checked**:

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
- Every field is made optional on the model side regardless of its type, so any field can come back `null` even when declared `str`. Downstream, a `null` field in a template renders as an empty string, and a `null` assigned to a non-nullable variable is ignored (see `references/variables.md`).
- A schema consisting of exactly one field named `__root__` means "the whole answer is this one value" (for example a bare JSON list, `{"__root__": {"type": "list[str]"}}`). It must be the only key. It passes validation and is implemented in the schema code; not exercised end to end here (**unverified**).

## 3. What the validator enforces, and what it does not

REST `POST /api/v1/agent/validate/` checks the config. **Checked**:

| Case | Result |
|---|---|
| Unknown key inside `structured_output` or a field | error |
| `variable_assignments` source `<agent_name>.output.<field>` where that agent has no `structured_output`, or the field is not in its schema | error |
| Type string such as `enum[a,b]` or `str[]` | error (use only the types listed in section 2) |
| Enabled but empty `schema` (`{}`) | error |
| `structured_output` on a `supervisor` agent | error (a supervisor cannot have structured output; put it on the workers) |
| `{{ <agent_name>.output.<field> }}` in a prompt or condition naming an agent or field that does not exist | **valid** (renders as an empty string, see `references/variables.md`) |

Agents saved before these checks existed keep loading; the checks run when a config is validated or saved. **Test every agent with structured output with a real execute call** and check that the JSON came back.

The in-product builder is stricter (it refuses fields that nothing reads and conditions that hold code); those checks are not part of the REST path.

## 4. What the answer looks like over REST

Where the result appears in the execute response (`POST /api/v1/runtime/{id}/execute/`, see `artaios-api`):

- It is an ordinary assistant message in `messages`. Its `content` is the JSON object **as a string**, pretty-printed with 2-space indent. Parse it with `json.loads`.
- Each message carries `agent_name`, so with several agents you can pick the one you want. The platform's final answer is just the last assistant message; if the last agent is the structured one, that is the JSON.
- There is no separate `structured_output` field in the REST response. A `metadata.structured_output` flag is **not** present on messages returned by the HTTP endpoint. Do not rely on it; identify the message by `agent_name` and by parsing.
- To keep an intermediate agent's JSON out of the response set `"streaming_config": {"show_output_to_user": false}` on that agent. The message then goes to the hidden (internal) history and its event is not published to the session stream. The fields stay readable by later steps (**unverified** on REST).
- Because the model writes the object, validate it in your client: check keys and types, and treat `null`s as missing.

## 5. How it is produced (and how it fails)

For a `react_agent` (the only agent type besides `supervisor`):

1. The agent runs its normal loop first: reasoning and tool calls, producing text turns. `structured_output` does not change that loop, so tools work as usual.
2. At the end of the agent's turn, a **second model call** turns the conversation (including all tool results) into the JSON object. It uses the agent's `llm_config.model`, or the platform default, through a schema-constrained call.
3. The object is stored in the shared run state under the key `<agent name>.output`, appended to the conversation as an assistant message with the JSON text, and then `variable_assignments` of that agent run.

Consequences:

- One extra model call per structured agent and turn.
- The free-text turn before the JSON call is also produced. By reading, nothing suppresses it, so with several `messages` the response can contain the agent's text followed by its JSON message. Take the last assistant message of that agent (or hide the agent, section 4).
- The JSON is emitted to streaming clients as **one** text chunk at the end of the turn, not token by token.
- **Failure ends the run.** If the second call fails (bad schema, provider error), the run ends in an error with the fixed message "The agent could not produce the required structured answer." and run error code `STRUCTURED_OUTPUT_FAILED`. There is no fallback to a free-text answer, so a later `{{ <agent_name>.output.<field> }}` never silently reads as empty because of this. This holds in a `workflow` and for the workers of a `supervisor` team. Budget refusals also end the run as an error.
- The context for the JSON call also lists earlier agents' structured outputs as "Previous Agent Outputs", so a later structured agent sees them without a template.

## 6. Interaction with multi-agent setups

- In a `workflow` the object is stored in the state shared by all agents of the run. A downstream agent reads it with `{{ <agent_name>.output.<field> }}` in its `system_prompt` or in an edge `condition`, or an agent copies it into a variable with `variable_assignments` (`references/variables.md`). The producer must run **before** the reader (upstream in the edges), else the value is empty.
- In a `supervisor` team the supervisor agent itself cannot have structured output (validation refuses it). Supervised workers (`react_agent`) can; the supervisor's own prompt cannot read their fields (see `references/variables.md`, section 6). Prefer a workflow when you need machine-readable results from several roles; see `references/semi-deterministic-workflows.md`.
- Branch conditions do not read the JSON programmatically: the condition text is rendered with the fields substituted and a model answers it (`references/multi-agent.md`).

## 7. Example

The pattern guide `references/semi-deterministic-workflows.md` has a complete multi-step example.


A two-agent workflow where the second agent reads the first one's fields is in `references/multi-agent.md` (example 2) and validates against the real models.
