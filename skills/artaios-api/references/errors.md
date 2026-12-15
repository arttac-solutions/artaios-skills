# Errors and debugging

## Shapes

1. Platform envelope (sessions, runtime, validate):
   `{"error": {"type": "<code>", "message": "<text>", "param": "<field>"?, "details": {...}?}}`
   Seen types: `validation_error`, `authentication_error`, `permission_denied`, `not_found`, `agent_error`, `configuration_error`, `ambiguous_target`, `environment_not_found`, `version_pin_not_public`, `no_active_execution`, `execution_error`, `internal_error`, `account_disabled`.
2. DRF default: `{"detail": "<text>"}` (authentication problems, many 404 and 403 on `/agent/`).
3. Field errors: `{"<field>": ["<text>"]}` or `{"system_config": ["<sentence>", ...]}` on agent create/update.
4. Invalid agent config (validate, create, update, import): `400` with
   `{"valid": false, "message": "Invalid configuration: ...", "errors": [{"message": ...}], "warnings": [...], "suggestions": [...]}`.
   Read every `errors[].message`; fix them all; validate again.

## Typical problems

| Symptom | Likely cause and fix |
|---|---|
| Auth failure (401/403) with a key | Key mistyped, expired, revoked, or the owner has no API access. Check `ARTAIOS_API_KEY` is set in this shell (`[ -n "$ARTAIOS_API_KEY" ]`, never echo it). |
| Auth failure with `agent_key` + Origin | Agent not `is_public`, no `origin_url`, origin not in the list (host and port must match), non-https origin that is not localhost, or you also sent an `x-api-key` (when a key header is present, public authentication is skipped). |
| 404 on `from-agent` | `agent_key` wrong (use `agent_key`, not `id`), or the agent is not visible to the key's owner (another company or not shared). |
| 400 `agent_key parameter is required` | Query parameter missing. |
| 404 on `/agent/{id}/` | `{id}` is the UUID `id`, not `agent_key`; or the agent is not visible. |
| 400 on create with `name` error | The owner already has an agent with that name; names are unique per owner. |
| `execute` hangs then 500 `execution_error` | Run exceeded the server wait (default 120 s) or failed; also happens when a tool waits for human approval. Remove approval-gated tools, shorten the task. |
| Answer is empty or `messages` has no assistant entry | The run ended with only tool activity or an error. Read `GET /runtime/{id}/messages`, and `status`. |
| 403 "Session access denied" on a public execute | The session was not created by a public `from-agent` call with the same agent. Create it with `agent_key` + Origin. |
| 403 `version_pin_not_public` | Public calls cannot send `version`; drop it. |
| Browser shows a CORS error | The page origin is not on the agent's `origin_url`, the agent is not public, or the agent was just saved (the allow-list refreshes on save). Check the exact scheme/host/port the page is served from. |
| `file://` page fails | Its origin is `null`; serve over `http://localhost:PORT`. |

## Debug order

1. `GET /api/v1/agent/` with the key: proves the key works.
2. `POST /api/v1/agent/validate/` with the config: proves the config.
3. `GET /sessions/from-agent/?agent_key=...` with the key, then `execute` with a trivial message: proves the agent.
4. Only then test the public path with `--origin`.
