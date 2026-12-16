# Variables and templates

Everything an agent config can carry between agents or receive from the caller: declared `variables`, the `{{ ... }}` template syntax, `variable_assignments`, and how the values arrive over REST.

Behaviour marked **checked** was confirmed against the platform; items that could not be confirmed say **unverified**.

For a pattern that combines variables with structured output in a fixed multi-step workflow, see `references/semi-deterministic-workflows.md`.

## 1. Declare variables (top-level `variables`)

Top-level `variables` is an object: variable name -> definition.

```json
"variables": {
  "tone":      {"type": "str",  "default": "friendly"},
  "attempts":  {"type": "int",  "default": 0},
  "tags":      {"type": "list[str]", "required": false, "default": ["new"]},
  "audit_log": {"type": "str",  "default": "start", "mode": "concat", "separator": " | "},
  "case_id":   {"type": "str",  "require_every_execution": true}
}
```

| Field | Type | Default | Meaning |
|---|---|---|---|
| `type` | string, required | none | Type notation: `str`, `int`, `float`, `bool`, `list`, `dict`, `any`, `list[str]`, `dict[str, int]`, `Optional[str]`, `str \| None`. Enums are not supported. |
| `description` | string, optional | none | Free text. |
| `default` | any | none | Value used when the caller sends none. May contain `{{ variables.key }}` (see section 5). `null` means "no default". |
| `required` | bool | `true` | If true the variable needs an input value or a default on the first execution of a session. |
| `require_every_execution` | bool | `false` | If true the caller must send the variable in `inputs` on **every** execute call, even when a stored value exists. |
| `mode` | `replace` or `concat` | `replace` | How `variable_assignments` write to it (section 4). Does not affect values from `inputs`. |
| `separator` | string | `" "` | Joiner for `concat`. |

Validator rules (**checked**):

- Name must match `^[a-zA-Z_][a-zA-Z0-9_]*$`.
- Reserved names, rejected: `user_input`, `history`, `full_history`, `prompts`, `variables`.
- `type` must parse, else `invalid BAML type`.
- `required: false` without a `default` is an error.
- `required: true` without a default is only a **warning** at validation time ("ensure it's provided via inputs at runtime"); the failure comes later, when the first execute runs without the value.
- Unbalanced `{{`/`}}` in a string default is an error.

## 2. Where templates work

One placeholder syntax, `{{ token }}` (spaces optional). It is resolved in exactly these places:

| Where |
|---|
| An agent's `prompt_config.system_prompt` (every agent type that builds a prompt) |
| An edge's `condition` text (boolean and literal) |
| A variable's string `default` (only `variables.*` / `inputs.*` tokens, a simpler resolver) |

Not templated, as far as known (**unverified** negative): `few_shot_examples`, `description`, tool arguments, tool `config`, `llm_config`. Put dynamic text into `system_prompt` or pass it in the user message.

Tokens (checked unless stated):

| Token | Resolves to |
|---|---|
| `{{ variables.name }}` | The variable's current value. Strings as is; dict/list as JSON text; bool as `True`/`False`. Only a flat name: `{{ variables.d.a }}` is **not** resolved (placeholder stays). |
| `{{ <agent_name>.output.<field> }}` | Field `field` of the structured output of the agent named `<agent_name>` (the agent must have `structured_output`). Nested dict/list values are rendered as JSON text; bool as `True`/`False`; a missing field becomes an empty string. |
| `{{ <agent_name>.output }}` | If that agent has a structured output: the whole object as JSON text. Otherwise the text of that agent's last assistant message (user-visible or internal). Empty string if it has not answered yet. |
| `{{ user_input }}` | Text of the latest user message (text blocks only). |
| `{{ history }}` / `{{ history[N] }}` | User-visible conversation as text, all or the last N messages. |
| `{{ full_history }}` / `{{ full_history[N] }}` | Same including hidden agents' messages and tool calls. |
| `{{ prompts.name }}` / `{{ prompts.name.version }}` | A prompt from the account's prompt library. Resolved when the config loads and again at run time. Fails the run if the prompt does not exist. Not usable without a user context. |

Substitution is repeated up to 10 passes, so a variable value that itself contains `{{ ... }}` is expanded too.

`<agent_name>` must be an agent name from the same config. The platform does not check at validation time that a placeholder names an existing agent, field or variable (**checked**: `{{ ghost.output.y }}` and `{{ variables.nope }}` validate). A typo or a missing variable gives an empty string at run time, not an error.

### What happens with a missing value

| Reference | Result at run time (**checked**) |
|---|---|
| `{{ variables.x }}`, `x` not in state | Empty string (like a missing `{{ <agent_name>.output.<field> }}`). |
| `{{ <agent_name>.output.<field> }}`, no such field or that agent has not run | Empty string. |
| `{{ <agent_name>.output }}`, that agent has not answered | Empty string. |
| Unknown token such as `{{ nosuch.thing }}` | Empty string. |

So order matters: an agent can only read the output of agents that ran **before** it (upstream in `edges`). Reading a later agent yields an empty string.

## 3. How a value gets into `variables`

Resolution happens once per execute call, before the first agent runs. Order, last wins:

1. Stored values of the session (from the previous turns of this session; the session state is checkpointed when `persistent_state` is true, the default).
2. `inputs` sent with this execute call, for names declared under `variables`.
3. For names still without a value: the declared `default` (template-substituted).
4. Agents then change variables during the run through `variable_assignments` (section 4).

Then the values are coerced to the declared type (`"2.5"` -> `2.5` for `float`, `"true"` -> `true` for `bool`) and type-checked; a mismatch fails (`'tags' expected list, got str`).

Rules that surprise people (all **checked**):

- **Undeclared inputs are ignored.** Sending `inputs: {"bogus": 1}` for a name not under `variables` is dropped silently.
- **Defaults are applied only for variables without a value.** An `inputs` value always beats the default, and beats a value stored from an earlier turn.
- **`required`** is enforced only on the **first** execution of a session (while no stored variables exist). Later turns reuse stored values. Error text: `Required variable 'x' not provided and has no default`. An empty value for a required variable is also an error (`has empty value`); `0` and `false` count as values.
- **`require_every_execution: true`** is enforced on every call: `Variable 'x' must be provided on every execution (missing from current inputs)`.
- **A variable that some agent assigns through `variable_assignments` is exempt** from both checks.
- **An empty-string default counts as "no default".** `{"type": "str", "default": ""}` with `required: true` fails the first execute; with `required: false` the variable is simply absent from state and `{{ variables.x }}` resolves to an empty string. Use a non-empty sentinel (`"none yet"`). `0` and `false` defaults work.
- **`{{ variables.key }}` inside a default reads the `inputs` of this call**, not other variables' defaults. `"default": "Hi {{ variables.customer }}"` renders `Hi ` when `customer` was not sent in `inputs`, even if `customer` has a default. A pure `"{{ variables.key }}"` default keeps the input's type; an input that is absent gives an empty value, which drops the default.

If assembly fails the run does not start. How it surfaces on REST is **unverified**; expect HTTP 500 with `error.type = "execution_error"` and the message above (see `artaios-api` `references/errors.md`).

## 4. `variable_assignments` (agent field)

On an agent: an object `variable name -> source`. It runs after the agent finished its turn.

| Source value | Meaning |
|---|---|
| `"<agent_name>.output.<field>"` | Copy a field of that agent's structured output. `<agent_name>` may be the agent itself or an earlier one. Nested paths `a.output.x.y` work for dicts. |
| `"<agent_name>.output"` | Copy the text of that agent's last assistant message. |
| any other string, number, bool | A static value, coerced to the variable's type (`"true"` -> `true`). A string counts as a static value unless its second dot-part is exactly `output`. |

Behaviour (**checked**):

- Values are coerced to the declared type (`"7"` -> `7` for `int`).
- `mode: concat` joins old and new with `separator` (`first | second`); `replace` overwrites. Concat on a non-string value stringifies it.
- A `null` field value does **not** overwrite a variable whose type is not nullable (a warning is logged, the old value stays).
- A failing assignment (missing field, bad coercion) is logged and skipped; the run continues.
- Assigned values persist across turns of the session (stored state).
- Write the source without braces. The runtime strips a surrounding `{{ }}`, but the **validator rejects** `"{{ a.output.f }}"` (it treats `{{ a` as an agent name). Use `"a.output.f"`.

Validator checks (**checked**): the variable must be declared; a `<agent_name>.output.<field>` source needs that agent to exist, to have `structured_output`, and the field to exist in its schema; a static value must coerce to the declared type.

The platform's in-product builder additionally refuses variables that nothing reads and `variable_assignments` outside multi-agent workflows. Those rules are not part of the REST validator; do not rely on them in either direction.

## 5. Passing values over REST

Variables are supplied **per execute call**, in the request body field `inputs` (an object):

```bash
python3 artaios.py POST /api/v1/runtime/$SID/execute/ \
  '{"content": "Draft the reply.", "inputs": {"tone": "formal", "case_id": "C-1042"}}'
```

- `inputs` is optional; `null` is treated as `{}`; a non-object is a 400.
- It is forwarded unchanged as the run's input variables.
- There is no `variables` field on session creation or on `GET /sessions/from-agent/`: the only REST entry point is `inputs` on execute. No other REST request carries it (**checked**).
- Because stored values survive between turns of one session, send `inputs` again whenever a value must change, and use `require_every_execution: true` for values (such as a case id) that must never be inherited from an earlier turn.
- Use a fresh session (`GET /sessions/from-agent/`) to start with clean variables and the first-execution rules.
- Whether the stored values survive when `persistent_state` is `false` is **unverified** (without checkpointing, each execute should start from defaults and `inputs`).

## 6. Supervisor teams

Variables are assembled for `architecture: supervisor` the same way, and the supervised (worker) agents can read `{{ variables.x }}` and `{{ other.output.field }}` in their prompts. The supervisor's own prompt is different: the routing and evaluation sub-agents are started from an explicit whitelist of state fields that does **not** include `variables` or `structured_outputs`. By reading, `{{ variables.x }}` in the **supervisor's** `system_prompt` therefore does not resolve (**unverified at run time**). Put dynamic values into the workers' prompts, or pass them in the user message.
