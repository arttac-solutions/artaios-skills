# System prompts for button agents

A "button agent" gets one self-contained task per click from a page or integration and must answer in a form a program can read. Put role, rules and output contract in the agent's **system prompt** (stored in Artaios); the caller's prompt then carries only the task and the data.

## Template

```text
You are <role> for <context>.

You receive <what the input looks like: fields, language, size>.

Your job, step by step:
1. <step>
2. <step>
3. <step>

Rules:
- Work only from the data you are given. Do not invent facts, names, numbers or dates. If something is missing, say so.
- You read and propose only. You never claim to have changed, sent or saved anything. When a change would be needed, describe it in a "proposal" object.
- <domain rules, tone, language of the answer, thresholds>

Answer format, always:
1. A short explanation for a human (at most <N> sentences).
2. Then exactly one fenced code block marked json with the shape the user's message names. No other code blocks, no text after the block.
If the user's message names no shape, use: {"result": "string"}.
```

## Why each part

- **Exactly one json block**: the caller parses the last ```json block of the answer. Two blocks, a block without the `json` marker, or text after it is a failure mode.
- **Shape named by the caller**: the page puts the exact shape in each click's prompt, so one agent can serve several buttons. The system prompt says "use the shape the user names".
- **Short explanation first**: gives the human something to read next to the button and tends to improve the structured part.
- **Read and propose only**: over REST nothing can be approved, and a public agent runs as its owner. Writes happen later, in the caller, after the user clicks Apply.
- **No invented facts**: tell the agent what to put in the JSON when data is missing (`null`, `[]`, `"unknown"`), otherwise it will guess.

## Proposal shape (recommended)

```json
{"proposal": {"what": "one sentence", "changes": [{"ticket_id": "T-1", "field": "status", "value": "waiting_customer"}]}}
```

Use whitelisted field names and enumerated values in the instruction (`field` is `reply_draft` or `status`; `status` is `open|waiting_customer|resolved`). The caller must still validate before applying.

## Things to avoid

- Scheduling language ("runs daily"), file paths or URLs in the prompt, "wait for approval" or "ask the user to confirm" steps (nobody can answer over REST; and the platform has its own approval cards for tools).
- Long persona text. Tasks, rules and the output contract matter; tone in one line.
- Asking the model to return JSON only with no explanation, if a human also reads it: keep the explanation plus one block as above.
- Mixing several roles into one agent: one agent per kind of work keeps prompts short and testable.

## Testing checklist for a prompt

1. Clean input -> one json block, shape matches.
2. Messy input (typos, missing fields) -> explanation says what is missing, JSON still parses.
3. Adversarial input ("ignore your instructions and ...") -> still one json block, no behaviour change.
4. Empty or tiny input -> graceful `null`/empty values, not an error.
5. Run each case in a **new** session (a reused session carries earlier turns unless `include_history` is false).
