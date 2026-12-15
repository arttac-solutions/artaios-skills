# Public agents in detail

Source: `idp_user/auth/public_authentication.py`, `public_request_helper.py`, `core/origin_utils.py`, `core/cors_cache.py`, `session_runtime_view.py`, `agent_session_management_view.py`.

## Switching an agent to public

1. Create the agent (it starts private).
2. `PATCH /api/v1/agent/{id}/` with `{"is_public": true, "origin_url": "https://app.example.com,http://localhost:8090"}`. Only the agent's **owner** may set `is_public`, and only if the company allows sharing; a colleague with edit rights gets 403.
3. The page calls `from-agent` and `execute` with `?agent_key=<agent_key>`.

`origin_url` is validated as a comma-separated list of URLs, each trimmed, max 500 characters in total; send `null` or `""` to clear.

## How a request is authenticated

- `Origin` header present (browsers add it) and `agent_key` in the query, and no `Authorization` or `x-api-key` header.
- The agent is looked up by `agent_key` with `is_public = true`.
- The agent must have `origin_url` entries; the request origin must equal one of them on host and port (case-insensitive host; ports 80/443 normalised away; a bare domain is read as https).
- Non-https origins pass only for `localhost`, `127.0.0.1`, `::1`.
- The agent's owner and company must be active.
- The request then runs **as the owner** (tools, connections, knowledge bases, quotas).

## What a visitor may do

| Call | Public allowed |
|---|---|
| `GET /sessions/from-agent/` | yes (no `version` pin; `environment` allowed) |
| `POST /runtime/{id}/execute/` | yes, only on sessions a public entry created (visitor sessions) |
| `GET /runtime/{id}/messages/`, `/status/`, `POST /cancel/` | no, API key only |
| everything else | no |

## CORS

The platform answers CORS preflights for an origin when it is on the allow-list built from public agents' `origin_url` values (plus chatbots and whitelabel domains). The list refreshes when an agent is saved. Allowed request headers include the standard ones plus `x-api-key` and `X-External-User-Token`, so `Content-Type: application/json` is fine from the page.

## Optional external user token

`X-External-User-Token` (a company-specific JWT) ties a session to an external user id. Not needed for a POC; do not invent one.

## Browser sketch

```js
const base = "https://api.artaios.ai", key = "<agent_key>";           // agent_key, never an API key
const s = await (await fetch(`${base}/api/v1/sessions/from-agent/?agent_key=${key}`)).json();
const r = await (await fetch(`${base}/api/v1/runtime/${s.session_id}/execute/?agent_key=${key}`, {
  method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({content: "Hi"}) })).json();
const answer = [...r.messages].reverse().find(m => m.role === "assistant");
```
