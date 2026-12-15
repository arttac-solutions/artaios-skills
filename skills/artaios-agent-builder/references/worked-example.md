# Worked example: a "Ticket Triage" agent for a button

Goal: an agent that classifies one support ticket and answers with an explanation plus one JSON block, ready to sit behind a "Classify ticket" button on a page served from `http://localhost:8090`.

Assumptions: `ARTAIOS_API_KEY` is exported by the human; `A=<path to artaios-api/scripts/artaios.py>`.

```bash
A=skills/artaios-api/scripts/artaios.py
python3 $A GET /api/v1/agent/                 # proves the key works (lists your agents)
```

## 1. Write the config

`config.json`:

```json
{
  "name": "Ticket Triage",
  "description": "Classifies one support ticket and summarizes it in one sentence.",
  "architecture": "workflow",
  "entry_point": "triage",
  "platform_defaults": {"scheduling": false, "memory": false, "delegation": false, "file_operations": false, "sandbox": false},
  "agents": [
    {
      "name": "triage",
      "agent_type": "react_agent",
      "description": "Classifies a support ticket.",
      "prompt_config": {
        "system_prompt": "You classify support tickets for a software company.\n\nFor each message you get a ticket with ticket_id, subject, customer and message text.\nWork only from the text you are given. Do not invent facts.\n\nAlways answer in this form:\n1. Two sentences for a human explaining the classification.\n2. Then exactly one fenced code block marked json with the shape the user asks for. No other code blocks.\n\nNever call tools that change anything."
      },
      "tools": []
    }
  ]
}
```

## 2. Validate

```bash
python3 $A POST /api/v1/agent/validate/ @config.json
# HTTP 200  {"valid": true, "message": "Configuration is valid", "warnings": [], "errors": [], "suggestions": []}
```

If `valid` is false (HTTP 400), read every `errors[].message`, fix `config.json`, repeat.

## 3. Create

```bash
python3 -c 'import json; print(json.dumps({"system_config": json.load(open("config.json"))}))' > create.json
python3 $A POST /api/v1/agent/ @create.json --raw > created.json
python3 -c 'import json; d=json.load(open("created.json")); print("id =", d["id"]); print("agent_key =", d["agent_key"])'
```

Expect HTTP 201 with `id`, `agent_key`, `name`, `is_public: false`, `version_number`. Name clash: `{"name": ["You already have an agent named ..."]}`; rename in the config.

## 4. Test

```bash
KEY=<agent_key>
python3 $A GET /api/v1/sessions/from-agent/ -q agent_key=$KEY --raw > session.json
SID=$(python3 -c 'import json; print(json.load(open("session.json"))["session_id"])')
cat > prompt.json <<'JSON'
{"content": "Task: classify this support ticket.\nticket_id: T-2001\nsubject: Cannot log in after password reset\ncustomer: Example Logistics AG\nmessage:\nI reset my password twice but the login says invalid credentials. My whole team is blocked.\n\nAnswer with a short explanation for a human, then exactly one JSON block in a fenced code block marked json with this shape: {\"category\": \"billing|technical|account|other\", \"priority\": \"low|medium|high\", \"summary\": \"string\"} . No other code blocks."}
JSON
python3 $A POST /api/v1/runtime/$SID/execute/ @prompt.json --raw > run.json
python3 - <<'PY'
import json, re
r = json.load(open("run.json"))
msgs = [m for m in r["messages"] if m.get("role") == "assistant"]
text = msgs[-1]["content"]
blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
print(text)
print("json blocks:", len(blocks))
print(json.loads(blocks[-1]))
PY
```

Pass criteria: exactly one json block, it parses, `category`/`priority` come from the allowed values. Try two more inputs (a billing question, an empty message).

## 5. Change the prompt

Edit `config.json` (the whole config), then:

```bash
python3 -c 'import json; print(json.dumps({"system_config": json.load(open("config.json"))}))' > update.json
python3 $A PATCH /api/v1/agent/$ID/ @update.json
python3 $A GET /api/v1/agent/$ID/versions/        # a new version appears
```

Open a **new** session to test the new version (old sessions keep their version).

## 6. Publish for the page

```bash
python3 $A PATCH /api/v1/agent/$ID/ '{"is_public": true, "origin_url": "http://localhost:8090"}'
# HTTP 200. 403 means the key owner is not allowed to publish: tell the human to set it in the studio.
python3 $A GET /api/v1/sessions/from-agent/ -q agent_key=$KEY --origin http://localhost:8090   # public path, no API key sent
```

Give the human the `agent_key` to put into the page's `CONFIG` (it is not a secret in the sense of an API key, but it is the access token of a public agent: do not post it in public places). Never give out the API key.

## 7. Clean up (optional)

`python3 $A DELETE /api/v1/agent/$ID/` (owner only, HTTP 204).
