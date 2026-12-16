# Multi-agent systems

How an Artaios config runs more than one agent: the two architectures that work, how agents hand over work, what they share, how branches are decided, and three complete example configs (plus a review loop).

Source paths are relative to the platform's `backend/` folder. **Checked** = run against the real config models or validator (throwaway script, no LLM calls). The example configs below were loaded through `SystemConfig` and `ConfigValidator` (all valid, no warnings); they were **not executed against a live model**. **Unverified** marks what could not be confirmed.

Default rule (from the platform's own builder guide, `codebase/amas/framework/tools/agent_config_files/building_guide.txt`): use one `react_agent` for almost everything, including chained actions. Use a supervisor team only when the human explicitly wants separate specialist roles, and a multi-step workflow only when a fixed order or a branch is required.

## 1. Architectures

`architecture` is an enum with five values (`codebase/amas/framework/core/types/architecture_types.py` `ArchitectureType`), but only two run (`codebase/amas/framework/execution_layer/system/system_manager.py` `_setup_architecture`):

| Value | Status |
|---|---|
| `workflow` (default) | Runs. Agents are graph nodes wired by `edges`. One agent needs no edges. |
| `supervisor` | Runs. One `supervisor` agent hands work to its `supervised_agents`; no `edges` allowed. |
| `routing`, `orchestration`, `collaboration` | **Pass validation, fail at run time** with `Unsupported architecture type ... Available types: ['workflow', 'supervisor']` (**checked**: a `routing` config with one agent validates). Do not use. |

Agent types: only `react_agent` and `supervisor` exist (**checked**: `llm_agent` -> `agent_type 'llm_agent' not found in registry`). A `supervisor` agent is allowed only in a `supervisor` architecture, exactly one per config; nested supervisors are rejected (`SystemConfig.validate_agents_for_architecture`, **checked**).

Other things that pass validation but are wrong (**checked**): two agents with the same `name` are not rejected, but `entry_point`, edges and `supervised_agents` refer to names, so keep them unique. `max_iterations: 0` is accepted.

## 2. What agents share

All agents of one run read and write one state object (`codebase/amas/framework/core/types/base_agent_state.py` `BaseAgentState`, used as `GlobalState`):

| State | Content | Who reads it |
|---|---|---|
| `messages` | The user-visible conversation: user turns and every agent answer that is shown to the user | each agent's history (`prompt_config.include_history`), `{{ history }}` |
| `internal_messages` | Answers of agents with `streaming_config.show_output_to_user: false`, plus internal traffic | history when `prompt_config.include_internal_messages` is true (default), `{{ full_history }}` |
| `structured_outputs` | `<agent>.output` -> the JSON of agents with `structured_output` | `{{ agent.output.field }}`, `variable_assignments` |
| `variables` | the declared variables | `{{ variables.x }}`, `variable_assignments` |
| `agent_instructions` | supervisor -> worker hand-over notes (section 3) | the worker's first prompt |

Defaults mean a later agent sees **everything** the earlier ones said (`include_history: true`, `include_internal_messages: true`). To make a step independent of the transcript and give it exactly the data it needs, set `prompt_config.include_history: false` and pass values with `{{ step.output.field }}` or `{{ variables.x }}` (see `references/variables.md`). The user's latest message is still included while `include_user_input` is true (default).

Each agent has its own `tools`, `knowledge_bases` and `llm_config`; only the state is shared. Tools, approvals, sandboxes and memory are per agent. REST has no human approval: keep approval-gated tools off every agent that runs over REST (see `SKILL.md`).

What the REST caller gets back: the execute response lists every user-visible message of the run in order, each with `agent_name` (`codebase/amas/views/api/v1/session_runtime_view.py` `extract_messages_from_events`). In a pipeline, set `streaming_config.show_output_to_user: false` on intermediate agents so that the response ends with the final agent's answer only (by reading the code; **unverified** on a live REST call).

## 3. Supervisor team

Config shape (**checked**; model `SupervisorAgentConfig` in `codebase/amas/framework/agents/supervisor_agent.py`). Set `entry_point` to the supervisor's name: the field must still name a valid agent, but the graph always starts at the supervisor (`SupervisorWorkflowAssembly.build_graph` adds `START -> supervisor`).

| Field (on the `supervisor` agent) | Default | Meaning |
|---|---|---|
| `supervised_agents` | required, at least one name | Agents of this config the supervisor can delegate to. Validated to exist. |
| `return_to_supervisor` | `true` | After a worker finishes, control returns to the supervisor, which evaluates and may delegate again or end the turn. `false`: the run ends after the first worker. |
| `max_handoffs` | `10` | **Not a handoff counter.** It is passed as `max_iterations` to the supervisor's internal routing/evaluation agents (`SupervisorAgent._create_composed_agent`), i.e. the tool-loop limit of each decision. The cap on a whole run is `recursion_limit`. |
| `tools` | `[]` | The supervisor's own tools, besides the handoff tool. |
| `prompt_config.system_prompt` | none | Appended to the platform's supervisor prompt (`codebase/amas/framework/agents/prompts/supervisor_agent.txt`). Describe the team and when to use whom. |
| `llm_config`, `knowledge_bases`, `kb_retrieval_mode` | | Used by the internal routing and evaluation agents. |

How a hand-over works (`codebase/amas/framework/architecture/supervisor.py` `SupervisorWorkflowAssembly`; `codebase/amas/framework/tools/handoff_tool.py` `AMASHandoffTool`):

1. The graph always starts at the supervisor. The supervisor is internally a ReAct agent with an extra tool `agent_handoff(target_agent, goal, context)`; `target_agent` is an enum of `supervised_agents`. It can also just answer without handing off.
2. The call stores an `AgentInstruction` (goal and context text) in state and routes to the worker node.
3. The worker's first prompt is `handoff_instructions.txt` (goal, context) prepended to the worker's own `system_prompt` (`llm_agent.py` `_build_enhanced_prompt`). The worker also sees the shared message history, so the supervisor's `goal` and `context` strings are the way to pass the task.
4. The worker runs its normal loop with its own tools. Its answer is shown to the user.
5. With `return_to_supervisor: true` control goes back to the supervisor in "evaluation" mode; the supervisor prompt tells it not to repeat a single worker's answer and to hand off again only for open points.
6. Worker failures return control to the supervisor instead of aborting the run.

Limits and gotchas:

- Workers cannot delegate to each other: only the supervisor holds `agent_handoff`. There is no second supervisor level.
- A run ends when the supervisor answers without a handoff, or at `recursion_limit` (section 6).
- Dynamic text: workers can use `{{ variables.x }}` and `{{ other.output.field }}`; the supervisor's own prompt probably cannot (`references/variables.md`, section 6).
- `structured_output` on the supervisor is accepted and ignored (`references/structured-output.md`).
- The platform default `delegation` (tools `list_agents`, `dispatch_agent`, `wait_for_agents`, `ask_dispatched_agent`) is a different mechanism: it starts *other saved agents* in separate unattended sessions. Its tools default to requiring human approval, so over REST set `"platform_defaults": {"delegation": false}` (`codebase/amas/framework/execution_layer/types/config_types.py` `PlatformDefaultsConfig`; `codebase/amas/framework/tools/agent_delegation/dispatch_agent.py`).

### Example 1: supervisor team (validated)

`tavily_search` is a read-only web search; swap or drop it as needed.

```json
{
  "name": "Research Desk",
  "description": "A coordinator that hands research questions to a researcher and writing jobs to a writer.",
  "architecture": "supervisor",
  "entry_point": "coordinator",
  "recursion_limit": 60,
  "platform_defaults": {
    "scheduling": false,
    "memory": false,
    "delegation": false,
    "file_operations": false,
    "sandbox": false
  },
  "agents": [
    {
      "name": "coordinator",
      "agent_type": "supervisor",
      "description": "Routes each request to the right specialist and closes the turn.",
      "prompt_config": {
        "system_prompt": "You lead a small desk. Send fact-finding to researcher and drafting to writer. When a specialist has answered, do not repeat their text; add at most one closing line."
      },
      "supervised_agents": [
        "researcher",
        "writer"
      ],
      "max_handoffs": 6,
      "return_to_supervisor": true
    },
    {
      "name": "researcher",
      "agent_type": "react_agent",
      "description": "Finds facts on the web and reports them with sources.",
      "prompt_config": {
        "system_prompt": "You research the goal you are handed. Search the web, then report the facts with their sources. Do not draft the final text."
      },
      "tools": [
        "tavily_search"
      ],
      "max_iterations": 8
    },
    {
      "name": "writer",
      "agent_type": "react_agent",
      "description": "Turns facts into a short, clear text.",
      "prompt_config": {
        "system_prompt": "You write the text the goal asks for, using only the facts in the conversation so far."
      }
    }
  ]
}
```

## 4. Workflow (graph)

A `workflow` config is a LangGraph graph (`codebase/amas/framework/architecture/workflow.py` `WorkflowAssembly`):

- `entry_point`: name of the first agent (or `START`). The platform wires `START -> entry_point` itself; the explicit `{"from": "START", "to": "<entry>"}` edge that the platform's own starter configs include is harmless and conventional. Do not point a `START` edge at a *different* agent than `entry_point` (both would start; **unverified**).
- Static edge: `{"from": "A", "to": "B"}`. Keys are literally `from` and `to`. `START` and `END` (also `__start__`/`__end__`) are the graph ends. A step with no outgoing edge ends the run.
- Cycles are allowed and not checked by the validator (**checked**: a loop validates). They are bounded by `recursion_limit` and each agent's `max_iterations`.
- Unreachable agents give a warning, not an error. Unknown edge endpoints are errors. `edges` on one agent only produce a "doesn't need edges" suggestion (**checked**).
- Several outgoing static edges from one agent are not a supported pattern; branch with a conditional edge instead (parallel fan-out behaviour is **unverified**).
- Dependencies between steps are expressed only by edge order plus templates. The agent fields `dependencies` (list of `{"agent": "<name>"}`) and `outputs` (list of strings) are accepted but nothing in the runtime reads them (searched `codebase/amas`; the source marks them TODO in `config_types.py` `BaseAgentConfig`). Leave them out.

### Example 2: linear pipeline passing structured output (validated)

Step 1 extracts facts as JSON (hidden from the response), assigns one field to a variable, and step 2 writes a reply from the fields. The caller can override `tone` per execute call with `inputs`.

```json
{
  "name": "Ticket To Reply",
  "description": "Extracts the facts of one support ticket, then drafts a reply in the requested tone.",
  "architecture": "workflow",
  "entry_point": "extractor",
  "platform_defaults": {
    "scheduling": false,
    "memory": false,
    "delegation": false,
    "file_operations": false,
    "sandbox": false
  },
  "variables": {
    "tone": {
      "type": "str",
      "default": "friendly"
    },
    "customer_name": {
      "type": "str",
      "default": "customer"
    }
  },
  "agents": [
    {
      "name": "extractor",
      "agent_type": "react_agent",
      "description": "Reads a support ticket and extracts its facts.",
      "prompt_config": {
        "system_prompt": "Read the support ticket the user sends. Extract the customer's name, the problem in one sentence, an urgency from 1 (low) to 5 (critical), and the facts a reply would still need."
      },
      "streaming_config": {
        "show_output_to_user": false
      },
      "structured_output": {
        "schema": {
          "customer_name": {
            "type": "str",
            "description": "The customer's first name, or 'customer' if unknown."
          },
          "problem": {
            "type": "str",
            "description": "The problem in one sentence."
          },
          "urgency": {
            "type": "int",
            "description": "1 (low) to 5 (critical)."
          },
          "missing_info": {
            "type": "list[str]",
            "description": "Facts a reply still needs; empty if none."
          }
        }
      },
      "variable_assignments": {
        "customer_name": "extractor.output.customer_name"
      }
    },
    {
      "name": "writer",
      "agent_type": "react_agent",
      "description": "Drafts the reply to the ticket.",
      "prompt_config": {
        "system_prompt": "Write a {{ variables.tone }} reply to {{ variables.customer_name }}.\nProblem: {{ extractor.output.problem }}\nUrgency (1-5): {{ extractor.output.urgency }}\nIf this list is not empty, ask for those facts at the end: {{ extractor.output.missing_info }}\nAnswer with the reply text only.",
        "include_history": false
      }
    }
  ],
  "edges": [
    {
      "from": "START",
      "to": "extractor"
    },
    {
      "from": "extractor",
      "to": "writer"
    },
    {
      "from": "writer",
      "to": "END"
    }
  ]
}
```

Run it:

```bash
python3 artaios.py POST /api/v1/runtime/$SID/execute/ \
  '{"content": "Hi, I am Dana. My invoice 4411 was charged twice. Please fix.", "inputs": {"tone": "formal"}}'
```

The reply to read is the last assistant message (`agent_name: "writer"`).

## 5. Conditional edges

An edge with a `condition` is a branch (`codebase/amas/framework/execution_layer/types/config_types.py` `DynamicEdge`; evaluators in `codebase/amas/framework/architecture/conditional_edges/`). **Every condition is decided by a model, not evaluated as code.** There is no expression language: `==`, `>=`, `len()` inside a condition are read as prose.

| `condition_type` | Extra field | The model decides | Target |
|---|---|---|---|
| `boolean` | `routing: {"yes": "<node>", "no": "<node>"}` (both keys required) | yes or no | `routing[answer]` |
| `literal` | `possible_outputs: [<node>, ...]` (non-empty) | one node name | that node |

How it runs (`boolean_edge.py`, `literal_edge.py`, `workflow.py` `_create_condition_evaluator`):

1. The `condition` text is template-substituted like a prompt (`{{ step.output.field }}`, `{{ variables.x }}`, ...).
2. The result is wrapped in a fixed routing prompt (`boolean_routing.txt` / `literal_routing.txt`) and sent as one schema-constrained model call. The model gets **only this text** (the call passes an empty context), not the conversation. Everything the decision needs must be put in with placeholders. For `literal`, write the condition as rules ("pick X for ..., Y for ..."); the prompt tells the model to apply the rules exactly.
3. Up to 3 attempts. An answer that is not `yes`/`no` (boolean) or not one of `possible_outputs` or `END` (literal) counts as a failed attempt. If all fail, a `ConditionError` event is emitted and the run goes to `END` (it does not take a default branch).
4. `END` can be used as a target in `routing` or `possible_outputs`; it is always an allowed output.

Other facts:

- `llm_model` (optional) selects the model for this decision. The validator rejects models whose provider is not supported for routing ("not compatible with BAML"); the supported set could not be confirmed (**unverified**), so leave it out unless needed.
- Validation (**checked**): `literal` without `possible_outputs`, `boolean` without both `yes` and `no`, and targets that are not agents or `START`/`END` are errors.
- A branch is evaluated after its source agent finishes, so the source's structured output is available to the condition.
- The routing call counts against the same LLM budget gate as agent calls.
- In YAML, quote `"yes"` and `"no"` (bare they parse as booleans). In JSON this is not an issue.
- The in-product builder additionally refuses conditions that look like code; the REST validator does not.

Boolean form:

```json
{"from": "classifier", "condition_type": "boolean",
 "condition": "The classifier set is_complaint = {{ classifier.output.is_complaint }}. Answer yes if that is true, otherwise no.",
 "routing": {"yes": "complaint_handler", "no": "replier"}}
```

### Example 3: branching workflow with a literal edge (validated)

```json
{
  "name": "Ticket Router",
  "description": "Classifies a support ticket and hands it to the billing, technical or general specialist.",
  "architecture": "workflow",
  "entry_point": "classifier",
  "platform_defaults": {
    "scheduling": false,
    "memory": false,
    "delegation": false,
    "file_operations": false,
    "sandbox": false
  },
  "variables": {
    "handled_by": {
      "type": "str",
      "default": "nobody"
    }
  },
  "agents": [
    {
      "name": "classifier",
      "agent_type": "react_agent",
      "description": "Decides which kind of ticket this is.",
      "prompt_config": {
        "system_prompt": "Classify the support ticket the user sends as billing, technical or general and summarise it in one sentence."
      },
      "streaming_config": {
        "show_output_to_user": false
      },
      "structured_output": {
        "schema": {
          "category": {
            "type": "str",
            "description": "One of: billing, technical, general."
          },
          "summary": {
            "type": "str",
            "description": "The ticket in one sentence."
          }
        }
      }
    },
    {
      "name": "billing_agent",
      "agent_type": "react_agent",
      "description": "Answers billing questions.",
      "prompt_config": {
        "system_prompt": "You are the billing specialist. Answer this ticket (category {{ classifier.output.category }}): {{ classifier.output.summary }}",
        "include_history": false
      },
      "variable_assignments": {
        "handled_by": "billing_agent"
      }
    },
    {
      "name": "tech_agent",
      "agent_type": "react_agent",
      "description": "Answers technical questions.",
      "prompt_config": {
        "system_prompt": "You are the technical specialist. Answer this ticket (category {{ classifier.output.category }}): {{ classifier.output.summary }}",
        "include_history": false
      },
      "variable_assignments": {
        "handled_by": "tech_agent"
      }
    },
    {
      "name": "general_agent",
      "agent_type": "react_agent",
      "description": "Answers everything else.",
      "prompt_config": {
        "system_prompt": "You answer general questions. Ticket: {{ classifier.output.summary }}",
        "include_history": false
      },
      "variable_assignments": {
        "handled_by": "general_agent"
      }
    }
  ],
  "edges": [
    {
      "from": "START",
      "to": "classifier"
    },
    {
      "from": "classifier",
      "condition_type": "literal",
      "condition": "The classifier put this ticket in the category '{{ classifier.output.category }}'. Pick billing_agent for billing, tech_agent for technical, general_agent for anything else.",
      "possible_outputs": [
        "billing_agent",
        "tech_agent",
        "general_agent"
      ]
    },
    {
      "from": "billing_agent",
      "to": "END"
    },
    {
      "from": "tech_agent",
      "to": "END"
    },
    {
      "from": "general_agent",
      "to": "END"
    }
  ]
}
```

### Example 4: loop with a boolean back-edge (validated)

The reviewer's `approved` flag decides between finishing and redrafting; its `feedback` flows back through a variable. The loop ends when the reviewer approves, or at `recursion_limit` (40 here).

```json
{
  "name": "Draft And Review Loop",
  "description": "Drafts a short text, has it reviewed, and redrafts until the reviewer approves.",
  "architecture": "workflow",
  "entry_point": "writer",
  "recursion_limit": 40,
  "platform_defaults": {
    "scheduling": false,
    "memory": false,
    "delegation": false,
    "file_operations": false,
    "sandbox": false
  },
  "variables": {
    "feedback": {
      "type": "str",
      "default": "No feedback yet.",
      "mode": "replace"
    }
  },
  "agents": [
    {
      "name": "writer",
      "agent_type": "react_agent",
      "description": "Writes or rewrites the text.",
      "prompt_config": {
        "system_prompt": "Write the text the user asked for in at most 80 words. Reviewer feedback on your previous attempt (ignore if it says there is none): {{ variables.feedback }}"
      },
      "streaming_config": {
        "show_output_to_user": false
      }
    },
    {
      "name": "reviewer",
      "agent_type": "react_agent",
      "description": "Approves the draft or says what to fix.",
      "prompt_config": {
        "system_prompt": "You review the latest draft in the conversation against the user's request. Approve it only if it is accurate, on topic and at most 80 words.",
        "include_history": 3
      },
      "streaming_config": {
        "show_output_to_user": false
      },
      "structured_output": {
        "schema": {
          "approved": {
            "type": "bool",
            "description": "True if the draft can be sent as it is."
          },
          "feedback": {
            "type": "str",
            "description": "What to fix; empty if approved."
          }
        }
      },
      "variable_assignments": {
        "feedback": "reviewer.output.feedback"
      }
    },
    {
      "name": "publisher",
      "agent_type": "react_agent",
      "description": "Returns the approved text.",
      "prompt_config": {
        "system_prompt": "Reply with the last draft from the writer, word for word, and nothing else.",
        "include_internal_messages": true
      }
    }
  ],
  "edges": [
    {
      "from": "START",
      "to": "writer"
    },
    {
      "from": "writer",
      "to": "reviewer"
    },
    {
      "from": "reviewer",
      "condition_type": "boolean",
      "condition": "The reviewer set approved = {{ reviewer.output.approved }}. Answer yes if that is true, otherwise no.",
      "routing": {
        "yes": "publisher",
        "no": "writer"
      }
    },
    {
      "from": "publisher",
      "to": "END"
    }
  ]
}
```

## 6. `recursion_limit` and runaway loops

`recursion_limit` (top level of the config) is the step budget of one turn, passed to the graph engine as its recursion limit (`codebase/amas/framework/architecture/base.py` `turn_step_budget`). Every agent step, branch evaluation and supervisor hand-over spends steps.

- Range: integer from 10 to 200, default 50. Values outside are validation errors (**checked**). The bounds and default come from deployment settings (`WORKFLOW_RECURSION_MIN`/`_MAX`/`_LIMIT` in `codebase/core/settings/defaults.py`); a deployment may change them.
- A config left at the default gets a larger budget in turns where an agent runs with a computer (`SANDBOX_TURN_STEP_BUDGET`); a value you set is used as is.
- Size it to the longest legitimate path: a supervisor with 3 delegations needs roughly 3 x (hand-over + worker steps + evaluation). Raise it for review loops, but also bound the loop in the prompt ("at most 3 attempts").
- What the caller sees when the limit is hit was not tested (**unverified**); expect a failed or truncated run rather than a clean answer.
- `persistent_state: false` disables checkpointing and is refused when any agent has an approval-gated tool (`codebase/amas/framework/architecture/guards.py` `assert_hitl_compatible`). Leave it at the default `true`.
