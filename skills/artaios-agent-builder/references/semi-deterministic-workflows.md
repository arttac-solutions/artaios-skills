# Semi-deterministic workflows (variables + structured output + multi-agent)

A pattern for systems where data flows from agent to agent and you want the same input to take the same path almost every time. It combines three features of the platform: a fixed `workflow` graph, `structured_output` between the agents and `variables` supplied by the caller. Read `multi-agent.md`, `structured-output.md` and `variables.md` for the details of each feature; this page is the recipe that joins them.

**Checked** marks what was confirmed against the platform's config validation and variable handling. The example config below validates with no errors. It was **not executed against a live model**, so test it (section 6) before you rely on it.

## 1. The idea

| Part | Role |
|---|---|
| Workflow edges | The control flow is fixed. You decide the order of the steps and where it branches; no model decides who runs next, except in a branch (see below). |
| Structured output | The hand-over contract. Each step answers with typed fields, so the next step reads `{{ <agent_name>.output.<field> }}` instead of re-reading free text. |
| Variables | Parameters the caller sends with each run through `inputs` (company name, tone, language, case id). They are the same in every step. |
| The model | Does only the judgement inside one step: extract, classify, write. |

Semi-deterministic, because a step is still a model call. The structure around the steps (order, fields, parameters) is fixed; the content of a field is not guaranteed.

One caveat about branches: a branch condition is itself a small model call that sees only the rendered condition text (`multi-agent.md`, section 5). Make it as close to a lookup as you can: put the structured field into the text and write the rules as "pick X if the category is a, Y if b, otherwise Z".

### When to use it

| Situation | Use |
|---|---|
| One task, one prompt, tools as needed | A single `react_agent`. This is the default; do not build a graph for it. |
| Fixed steps, each needing the previous step's result, perhaps a branch | This pattern. |
| The set of steps is not known in advance; specialists are picked while the conversation goes on | A `supervisor` team. The supervisor itself cannot have structured output (validation refuses it), and it cannot read `{{ variables.x }}` in its own prompt; its workers can do both. |

## 2. Design recipe

1. **List the steps** as verbs: extract, classify, draft. One job per agent.
2. **Define each step's output fields.** Ask what the next step really needs. Keep the schema to a few fields (2 to 5). Every extra field is one more thing that can come back wrong.
3. **Use only the allowed types:** `str`, `int`, `float`, `bool`, `list[str]`, `dict`, `Optional[str]` and the like. There are no enums and no nested objects. For a choice, declare a `str` and list the allowed values in the field `description` and again in the prompt.
4. **Declare the variables** the caller controls. Give a `default` to every one that has a sensible value. A variable with no default is required: the first execute of a session fails with `Required variable 'x' not provided and has no default` when `inputs` lacks it. A `{{ variables.x }}` that is not declared, or not set, becomes an **empty string** with no error (checked). So declare every variable you reference.
5. **Wire the reads.** In a later agent's `system_prompt`, write `{{ <agent_name>.output.<field> }}` and `{{ variables.<name> }}`. An agent can only read agents that ran before it; a later one reads as empty. A typo in a name also reads as empty and validates without a warning, so check every name by hand.
6. **Branch** with a `literal` edge whose `condition` contains the field, and list every target in `possible_outputs`. Send each branch to `END` or to a shared next step.
7. **Hide the middle.** Set `streaming_config.show_output_to_user: false` on every agent except the last, so the response ends with the final answer.
8. **Give each step `include_history: false`** when it needs only the fields you pass it. Then the step cannot be confused by the earlier text.

## 3. Failure behaviour

- A step with `structured_output` whose structured answer fails (provider error, schema the model cannot satisfy) **ends the run in an error**: the message is "The agent could not produce the required structured answer." with code `STRUCTURED_OUTPUT_FAILED`. The run does not continue with an empty hand-over. This holds for a workflow and for the workers of a supervisor team.
- A bad type, an empty schema or `structured_output` on a supervisor is refused when the config is validated or saved, not at run time.
- A missing variable becomes an empty string, so a prompt can silently lose its parameter. Prevent it: give the variable a `default`, or leave it required (no default) so a missing value fails the first execute with a clear message. Use `require_every_execution: true` for a value such as a case id that must be sent on every call.
- A field can still come back `null` or empty even when it is declared `str`; it then renders as an empty string. Tell the next prompt what to do when a value is empty ("if the request is empty, ask the sender to resend it").
- A branch whose model call gives no valid answer after three attempts ends the run at `END` instead of picking a default branch. Keep the rules unambiguous and always include an "anything else" target.

## 4. Worked example: inbound request triage

Steps: `extractor` (facts) -> `classifier` (category and urgency) -> branch on `category` -> one of three drafters. The caller sends `company_name` (required) and optionally `tone`. Validates with one expected warning: `company_name` is required and has no default.

```json
{
  "name": "Request Triage",
  "description": "Extracts the facts of an inbound request, classifies it, routes it to a specialist drafter and returns a reply draft.",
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
    "company_name": {
      "type": "str",
      "description": "Name of the company that signs the reply. Must be sent in inputs on the first call."
    },
    "tone": {
      "type": "str",
      "default": "friendly"
    }
  },
  "agents": [
    {
      "name": "extractor",
      "agent_type": "react_agent",
      "description": "Reads the inbound request and extracts its facts.",
      "prompt_config": {
        "system_prompt": "Read the inbound request the user sends. Extract the sender's first name, the request in one sentence, and the facts a reply would still need.",
        "include_history": false
      },
      "streaming_config": {
        "show_output_to_user": false
      },
      "structured_output": {
        "schema": {
          "sender_name": {
            "type": "str",
            "description": "The sender's first name, or 'there' if unknown."
          },
          "request": {
            "type": "str",
            "description": "What the sender wants, in one sentence."
          },
          "missing_info": {
            "type": "list[str]",
            "description": "Facts a reply still needs; empty list if none."
          }
        }
      }
    },
    {
      "name": "classifier",
      "agent_type": "react_agent",
      "description": "Puts the request into one category and rates its urgency.",
      "prompt_config": {
        "system_prompt": "Classify this request: {{ extractor.output.request }}\nCategory must be exactly one of: billing, technical, other. Billing means invoices, payments, prices or contracts. Technical means errors, outages or how-to questions about the product. Everything else is other.\nUrgency is 1 (can wait) to 5 (blocks the sender now).",
        "include_history": false
      },
      "streaming_config": {
        "show_output_to_user": false
      },
      "structured_output": {
        "schema": {
          "category": {
            "type": "str",
            "description": "Exactly one of: billing, technical, other."
          },
          "urgency": {
            "type": "int",
            "description": "1 (can wait) to 5 (blocks the sender now)."
          }
        }
      }
    },
    {
      "name": "billing_drafter",
      "agent_type": "react_agent",
      "description": "Drafts the reply to a billing request.",
      "prompt_config": {
        "system_prompt": "Write a {{ variables.tone }} reply to {{ extractor.output.sender_name }}, signed by {{ variables.company_name }}.\nTheir billing request: {{ extractor.output.request }}\nUrgency (1-5): {{ classifier.output.urgency }}\nName the invoice or contract they must send if it is missing. Still needed: {{ extractor.output.missing_info }}\nAnswer with the reply text only.",
        "include_history": false
      }
    },
    {
      "name": "technical_drafter",
      "agent_type": "react_agent",
      "description": "Drafts the reply to a technical request.",
      "prompt_config": {
        "system_prompt": "Write a {{ variables.tone }} reply to {{ extractor.output.sender_name }}, signed by {{ variables.company_name }}.\nTheir technical request: {{ extractor.output.request }}\nUrgency (1-5): {{ classifier.output.urgency }}\nAsk for the error message and the steps to reproduce if they are missing. Still needed: {{ extractor.output.missing_info }}\nAnswer with the reply text only.",
        "include_history": false
      }
    },
    {
      "name": "general_drafter",
      "agent_type": "react_agent",
      "description": "Drafts the reply to any other request.",
      "prompt_config": {
        "system_prompt": "Write a {{ variables.tone }} reply to {{ extractor.output.sender_name }}, signed by {{ variables.company_name }}.\nTheir request: {{ extractor.output.request }}\nStill needed: {{ extractor.output.missing_info }}\nAnswer with the reply text only.",
        "include_history": false
      }
    }
  ],
  "edges": [
    {"from": "START", "to": "extractor"},
    {"from": "extractor", "to": "classifier"},
    {
      "from": "classifier",
      "condition_type": "literal",
      "condition": "The category is '{{ classifier.output.category }}'. Pick billing_drafter if the category is billing, technical_drafter if it is technical, general_drafter for anything else.",
      "possible_outputs": ["billing_drafter", "technical_drafter", "general_drafter"]
    },
    {"from": "billing_drafter", "to": "END"},
    {"from": "technical_drafter", "to": "END"},
    {"from": "general_drafter", "to": "END"}
  ]
}
```

What to notice:

- The extractor and the classifier are hidden; only the drafter's reply is user-visible, so the last assistant message of the execute response is the draft.
- The classifier reads `{{ extractor.output.request }}`, the branch reads `{{ classifier.output.category }}`, each drafter reads fields from both and the variables. Nothing re-reads free text.
- `category` is a `str` whose allowed values are spelled out twice (prompt and field description), because there are no enums.
- The three drafters share the same shape; only the guidance differs. Add a branch by adding an agent, one name in `possible_outputs` and one edge to `END`.
- Fields are kept small: three in the extractor, two in the classifier.

## 5. Calling it

Create and validate the agent as in `worked-example.md`, then get a session and execute once. The caller sends the raw request as `content` and the parameters as `inputs`:

```bash
python3 artaios.py GET /api/v1/sessions/from-agent/ -q agent_key=$AGENT_KEY      # -> session_id
python3 artaios.py POST /api/v1/runtime/$SID/execute/ '{
  "content": "Hi, I was charged twice for invoice 4711 this month. Please fix this today, my accountant is waiting. Regards, Maria",
  "inputs": {"company_name": "Northwind GmbH", "tone": "formal"}
}'
```

The response lists the visible messages in `messages`; take the last assistant message (`role == "assistant"`) as the draft. Use a fresh session per request: stored variable values from an earlier turn are reused otherwise, and `required` is only checked on the first execute of a session.

### From a POC page button

One button needs one agent key and one execute call. The page does not know about the steps; it sends the text and the parameters and shows the last assistant message.

```js
const base = "https://api.artaios.ai", key = "<agent_key>";               // public agent key, never an API key
async function draftReply(text, settings) {
  const s = await (await fetch(`${base}/api/v1/sessions/from-agent/?agent_key=${key}`)).json();
  const r = await (await fetch(`${base}/api/v1/runtime/${s.session_id}/execute/?agent_key=${key}`, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({content: text, inputs: {company_name: settings.company, tone: settings.tone}})
  })).json();
  return [...r.messages].reverse().find(m => m.role === "assistant")?.content ?? "";
}
```

Make the agent public first (`artaios-api`, `references/public-agents.md`). The page template in `artaios-poc-page` already handles the session, the execute call, errors and the busy state; pass `inputs` as described there.

## 6. Testing

- Run **each branch** with a fixed input that should take it (a billing text, a technical text, something else) and check which drafter answered. The reply for a different drafter should differ in the guidance it follows.
- Temporarily set `show_output_to_user: true` on the extractor and the classifier, or run the agent in the product's chat, to read their JSON. Check every field: right keys, right types, no `null`, values from the allowed list.
- Test the edges: an empty request, a request in another language, a request that fits two categories, and a missing `inputs` value (a required variable must fail the first execute with a clear message).
- A failed structured answer must show up as an error, not as a wrong draft. If you see a draft built on empty fields, a field name in a prompt is probably misspelled.
- Repeat the same input a few times. A branch that flips between runs needs clearer rules in the `condition` or in the classifier's field description.
- Re-validate after every edit with `POST /api/v1/agent/validate/` and read the warnings.
