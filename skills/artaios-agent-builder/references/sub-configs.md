# Sub-configs: field reference

One line per field for the optional blocks of an agent config. For the variable system, structured output and multi-agent wiring see `variables.md`, `structured-output.md` and `multi-agent.md`.

Source paths are relative to the platform's `backend/` folder. **Checked** = loaded through the real config models in a throwaway script. Unknown keys are rejected everywhere (`extra="forbid"`), so a typo is a validation error.

Note on "builder access": some fields are marked hidden, editor-only, locked or advanced (`codebase/amas/framework/execution_layer/types/builder_access.py` `BuilderAccess`). These markers restrict only the in-product builder agent. The REST API accepts them like any other field; where a field is "admin-controlled" below, a non-admin write may still be ignored or refused by access rules (unverified per field).

## Top level (`SystemConfig`)

Model: `codebase/amas/framework/execution_layer/types/config_types.py` `SystemConfig`.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `name` | string, 3-100 chars | required | Agent name. |
| `description` | string, max 4000 | required | What the system does. |
| `architecture` | `workflow` \| `supervisor` (others do not run) | `workflow` | See `multi-agent.md`. |
| `entry_point` | string | required | First agent's name or `START`. |
| `agents` | list, at least 1 | required | The agents. |
| `edges` | list | `[]` | Workflow wiring; forbidden for `supervisor`. |
| `variables` | object | `{}` | See `variables.md`. |
| `recursion_limit` | int 10-200 | 50 | Step budget per turn (bounds come from deployment settings). |
| `save_messages` | bool | `true` | Persist messages in the session. |
| `persistent_state` | bool | `true` | Checkpoint the graph state (needed for variables across turns and for approvals). |
| `memory_config` | object | none | Global memory (below). Agent-scoped modules are not allowed here. |
| `platform_defaults` | object | all on | Switches for built-in capabilities (below). |

### `platform_defaults`

Model `PlatformDefaultsConfig` (same file). All booleans, default `true`. Absent block = all on.

| Flag | Turns off |
|---|---|
| `scheduling` | scheduling tools (list agents, schedule/manage/update/delete tasks) |
| `memory` | the memory tool and the default global memory config |
| `delegation` | `list_agents`, `dispatch_agent`, `wait_for_agents`, `ask_dispatched_agent` |
| `file_operations` | session file tools (generate/read/search/spreadsheet) |
| `sandbox` | the default computer for agents (never given in public chats anyway) |
| `tool_calls_from_code` | scripts on a computer calling the agent's tools |

For agents used over REST, switch off all of them unless needed (as `SKILL.md` recommends): several of these tools pause for human approval, which nobody can give over REST.

## Agent fields (`react_agent`)

Model: `ReActAgentConfig` in `codebase/amas/framework/agents/react_agent.py`, extending `LLMAgentConfig` (`codebase/amas/framework/agents/llm_agent.py`) and `BaseAgentConfig` (`config_types.py`).

| Field | Type | Default | Meaning |
|---|---|---|---|
| `name` | string | required | Unique name used by edges, `entry_point`, templates. |
| `agent_type` | `react_agent` \| `supervisor` | required | |
| `description` | string | `""` | What it does; other agents read it. |
| `prompt_config` | object | none (a generic prompt is used) | See below. |
| `llm_config` | object | platform default model | See below. |
| `tools` | list | `[]` | See below. |
| `max_iterations` | int | 50 (deployment setting `REACT_AGENT_MAX_ITERATIONS`) | Max reason/act loops per turn. |
| `knowledge_bases` | list | `[]` | See below. |
| `kb_retrieval_mode` | `tool` \| `static` | `tool` (react), `static` (base class) | `tool`: the agent gets a `query_knowledge_base` tool and decides when to search. `static`: retrieval runs before every reasoning step and is added to the prompt. |
| `streaming_config` | object | see below | Which events are emitted. |
| `structured_output` | object | none | `structured-output.md`. |
| `variable_assignments` | object | none | `variables.md`. |
| `memory_config` | object | none | Agent-level memory (below). |
| `skills`, `skills_scope` | list, `assigned` \| `visible` | `[]`, `assigned` | Below. |
| `sandbox` | object | none | A computer for the agent (below). |
| `dependencies`, `outputs` | list | `[]` | Accepted, **not used by the runtime**. |
| `metadata` | object | `{}` | Free-form, hidden from the builder. |

Supervisor-only fields: `supervised_agents`, `max_handoffs`, `return_to_supervisor`, `tools` (`multi-agent.md`).

## `prompt_config`

Model `PromptConfig` in `config_types.py`.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `system_prompt` | string | `""` | The instructions; supports `{{ ... }}` templates. |
| `few_shot_examples` | list of `{input, output}` | `[]` | Both keys required (else an error); entries that are empty after trimming are skipped. Not templated. |
| `include_history` | `true` \| `false` \| positive int | `true` | All, none, or the last N messages. `0` is an error (**checked**). |
| `include_user_input` | bool | `true` | Include the latest user message. |
| `include_media_in_history` | bool | `false` | Keep images/files of older messages. The current message's media is always kept. |
| `include_internal_messages` | bool | `true` | Include the output of hidden agents in the history. |

## `llm_config`

Model `LLMConfig` in `config_types.py`.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `model` | string | platform default | A model name or display name; unknown names are rejected with the list of valid options (**checked**). Leave unset unless the human asks. |
| `temperature` | float 0-2 | 0.7 | Accepted, but the platform treats it as system-managed. Do not set. |
| `max_tokens` | int > 0 | none | Output limit. |
| `api_key` | string | none | Hidden field. Never set. |

## `streaming_config`

Model `StreamingConfig` in `config_types.py`. Over REST (one blocking call) only the visibility flags matter.

| Field | Default | Meaning |
|---|---|---|
| `enable_streaming` | `true` | Stream tokens to streaming clients. |
| `show_tool_to_user` | `true` | Emit tool-call events. |
| `show_output_to_user` | `true` | Emit the agent's text. `false` hides the agent from the user-visible conversation (its output lands in the internal history; the REST `messages` list omits it, by reading the code). |
| `show_reasoning` | `false` | Emit thinking events. |
| `reasoning_effort` | none | How hard the model thinks; falls back to user and deployment defaults. |
| `show_memory` | `true` | Emit memory-query events. |
| `send_preview_snippet` | `false` | Generate an introduction snippet. |
| `main_chatbox` | `false` | Marks the main chat agent (UI). |

## `tools[]`

Each entry is a tool name string or an object (`ToolConfig`, `codebase/amas/framework/execution_layer/types/tool_config.py`). The list type is `str | dict | ToolConfig`, so an object is not forced to carry every `ToolConfig` field (**checked**: `{"name": "x"}` loads; the validator resolves it by `tool_type`, else `name`).

| Field | Meaning |
|---|---|
| `name` | Display/instance name. |
| `tool_type` | Registry name of the tool. Wins over `name` when resolving. |
| `enabled` | `true` by default. Declared on the model, but the tool set-up code (`codebase/amas/framework/architecture/base.py` `_initialize_tools`) does not read it (**unverified**: not found anywhere in the tool path). Remove a tool from the list instead of setting `false`. |
| `config` | Tool-specific settings (an object, or a YAML string). The model-level check only logs a warning; the REST validator instantiates each tool with its config and reports errors (`ConfigValidator._validate_tool_instantiation`). |
| `hitl_config` | Approval behaviour (below). |

An unknown or not-permitted name fails with `Tool '<name>' not found in registry or access denied`. Listing a shell tool (`shell_execute`, ...) needs a `sandbox` block on the agent (**checked**). Tools that need an outside account also need that account connected by the key owner.

`hitl_config` (`HITLConfig`, same file; precedence documented in the module docstring):

| Field | Default | Meaning |
|---|---|---|
| `requires_human_approval` | `false` | Opt in: pause for approval before this use of the tool. Only adds; never removes a requirement. |
| `disable_human_approval` | `false` | Opt out of a default-on pause. Honoured only for tools that declare "default on"; ignored for mandatory ones and platform mandates. |
| `mandate_human_approval` | `false` | Admin policy; leave alone. |
| `confirmation_prompt` | none | Text shown on the approval card. |

Over REST nobody can approve, so avoid tools that pause (`SKILL.md`, "Tools, approvals and REST").

## `knowledge_bases[]`

Entry model `KnowledgeBaseInstanceConfig` in `codebase/amas/framework/execution_layer/types/knowledge_base_config.py`. The list also accepts a bare string (a knowledge-base id); how a bare string is resolved at run time is **unverified**, so use objects.

| Field | Default | Meaning |
|---|---|---|
| `name` | required | Instance name (no control characters, max 255). |
| `knowledge_base_type` | required | `milvus` for the platform's own knowledge bases (ids from `GET /api/v1/knowledge-bases/`). The enum has one more value for an external connector that this reference does not cover. |
| `id` | none | The knowledge base id. The validator looks it up and checks the embedding model. |
| `enabled` | `true` | |
| `config` | `{}` | Retrieval settings, validated per type. For `milvus` (`MilvusQueryConfig` in `codebase/amas/framework/knowledge_base/external/milvus/milvus_config.py`): `top_k` (1-1000, default 10), `strategy` (`dense` default, `hybrid`, `bm25`, `hybrid_rrf`), `score_threshold` (0-1), `filters`, `offset`, `search_ef`, `max_num_query_expansions` (0-5), `query_model`, `embedding_model`. |
| `description` | none | Shown to the agent. |

Checked with the model (no database): `{"name": "handbook", "knowledge_base_type": "milvus", "id": "<uuid>", "config": {"top_k": 8, "strategy": "hybrid", "score_threshold": 0.3}}` loads. The REST validator also needs the id to exist, so it could not be run offline.

## `memory_config` (system and agent level)

Models in `codebase/amas/framework/execution_layer/types/memory_config.py`. Memory needs the memory service of the deployment and may be refused by account permissions on save (**unverified** per account).

System level `MemoryConfig`: `auto_save` (`true`), `auto_save_trigger` (`on_interval_turns` default, or `manual`), `auto_save_interval` (turns; defaults to 10 when `auto_save` is on; an error when `auto_save` is `false`), `num_results` (1-100, default 10), `llm_model` (model for extraction), `modules` (list).

Module `MemoryModuleConfig`: `name` (unique), `scope` (`company`, `user`, `agent`, `session`, `space`; required), `auto_save` (`true`), `auto_save_trigger`, `auto_save_interval`, `relevance_prompt`, `space_id` (required for `space`; letters, digits, `_`, `-`).

Agent level `AgentMemoryConfig`: `modules`, `num_results`, `auto_save`, `auto_save_trigger`, `auto_save_interval`. Scope rules (**checked**): the agent level allows only `agent` and `session` scopes; the system level forbids `agent`. `relevance_prompt` belongs on a module, not at the top of a memory block.

## `skills`, `skills_scope`, `sandbox`

Gated by an account entitlement (computers and skills); the in-product builder refuses them without it. Models: `SkillInstanceConfig` in `codebase/amas/framework/execution_layer/types/skill_config.py`, `SandboxConfig` in `codebase/amas/framework/execution_layer/types/sandbox_config.py`. Not for public or button agents.

| Field | Default | Meaning |
|---|---|---|
| `skills[]` | `[]` | A skill name string or `{name, id?, enabled}`. Names follow the skill-file naming rule. |
| `skills_scope` | `assigned` | `assigned`: only the listed skills. `visible`: also every skill the acting user can see. |
| `sandbox.profile` | `default` | Sandbox policy profile (1-64 chars). |
| `sandbox.computer` | none | `personal` (the user's own computer, files persist across chats), a computer UUID, or unset (a new computer per chat). |
| `sandbox.tool_calls_from_code` | `true` | Scripts may call the agent's tools. |

`sandbox` and `skills` entries load through the model (**checked**); whether a given account may use them is decided at save and run time.

## One valid config using the common blocks (validated)

Loaded through `SystemConfig` and `ConfigValidator` (valid, no warnings). It has no knowledge base because the validator needs a real id.

```json
{
  "name": "Sub Config Tour",
  "description": "One agent that shows the optional sub-configs in a single valid config.",
  "architecture": "workflow",
  "entry_point": "assistant",
  "save_messages": true,
  "persistent_state": true,
  "recursion_limit": 50,
  "platform_defaults": {
    "scheduling": false,
    "memory": true,
    "delegation": false,
    "file_operations": true,
    "sandbox": false
  },
  "memory_config": {
    "auto_save": true,
    "auto_save_interval": 10,
    "num_results": 5,
    "modules": [
      {
        "name": "user_prefs",
        "scope": "user",
        "relevance_prompt": "Keep stable user preferences."
      }
    ]
  },
  "agents": [
    {
      "name": "assistant",
      "agent_type": "react_agent",
      "description": "Answers questions from the web and keeps long-term user preferences.",
      "prompt_config": {
        "system_prompt": "You answer concisely.",
        "include_history": 10,
        "include_user_input": true,
        "include_media_in_history": false,
        "include_internal_messages": true,
        "few_shot_examples": [
          {
            "input": "Capital of France?",
            "output": "Paris."
          }
        ]
      },
      "llm_config": {
        "max_tokens": 2000
      },
      "max_iterations": 12,
      "streaming_config": {
        "enable_streaming": true,
        "show_tool_to_user": true,
        "show_output_to_user": true,
        "show_reasoning": false
      },
      "tools": [
        "wikipedia_search",
        {
          "name": "tavily_search",
          "tool_type": "tavily_search",
          "enabled": true,
          "hitl_config": {
            "requires_human_approval": false
          }
        }
      ],
      "memory_config": {
        "num_results": 8,
        "modules": [
          {
            "name": "episodes",
            "scope": "session"
          }
        ]
      }
    }
  ]
}
```
