# Endpoint reference (API key access)

Base: `https://api.artaios.ai`. Every path below starts with `/api/v1`. Send `x-api-key`. Verified in `amas/views/api/v1/urls.py` and the views it routes to (develop, 2026-12). The live schema (`/api/v1/schema/`) is the final word for field-level detail.

**Slashes:** `sessions`, `runtime/...` accept paths with or without a trailing slash. The router-based resources (`agent/`, `collections/`, `files/`, `knowledge-bases/`) need the trailing slash; always send it.

**Singular vs plural:** the agent resource is `/api/v1/agent/` (singular). Some public docs pages and an old README in the platform repo say `/api/v1/agents/`; that route does not exist in the source.

## Agents (details in the `artaios-agent-builder` skill)

| Method and path | Purpose |
|---|---|
| `GET /agent/` | List visible agents: `{count, next, previous, results[]}` |
| `POST /agent/` | Create. Body `{"system_config": {...}, "origin_url": "..."?}` -> 201 |
| `GET /agent/{id}/` | One agent (no `system_config` in the response) |
| `PATCH /agent/{id}/` | Change `system_config` (full config), `origin_url`, `is_public`, `icon`, `conversation_starters`, `external_auth_config` |
| `DELETE /agent/{id}/` | Delete (owner only, 204) |
| `GET /agent/{id}/versions/` | `{count, results[{id, version_number, created_at, updated_at}]}` newest first |
| `GET /agent/{id}/versions/current/` | Live config; `?raw=true` for the stored version |
| `GET /agent/{id}/versions/{version_id}/` | One version by UUID or label such as `v3` |
| `POST /agent/{id}/import_yaml/` | Body `{"yaml_content": "<yaml text>"}`; replaces the config |
| `POST /agent/validate/` | Body = the config itself (not wrapped). 200 valid / 400 invalid |

`{id}` is the agent's `id` (UUID). Sessions use the agent's `agent_key` instead.

## Sessions

| Method and path | Purpose |
|---|---|
| `GET /sessions/from-agent/?agent_key=K[&version=v2 \| &environment=test]` | New session from a saved agent -> 201 `{success, session_id, config_hash, agent_id, agent_name, version, environment}`. Public (agent_key + Origin) or API key. `version` and `environment` together -> 400 `ambiguous_target`. Unknown environment -> 404 `environment_not_found`. |
| `DELETE /sessions/from-agent/?agent_key=K` | Delete the caller's sessions of that agent |
| `POST /sessions` | New session from an inline config (body = the config, same shape as `system_config`) -> 201 `{success, session_id, config_hash}`. Handy for tests without saving an agent. |
| `GET /sessions/default-agent` | Session with the platform's general agent |
| `GET /sessions` | List the caller's sessions (paginated) |
| `GET /sessions/{id}` | Session details |
| `DELETE /sessions/{id}` | Delete the session |
| `DELETE /sessions/delete-all` | Delete all of the caller's sessions (destructive) |

Session ids are UUIDs; a non-UUID id answers 404.

## Runtime

| Method and path | Purpose |
|---|---|
| `POST /runtime/{id}/execute` | Run a message to completion. Body: `content` (string, or list of content blocks), optional `inputs` (object), `correlation_id`, `timezone` |
| `GET /runtime/{id}/messages` | `{session_id, messages[{id, role, content, agentName, run_id, tool_calls, metadata, created_at}], total}` |
| `GET /runtime/{id}/status` | `{id, status, created_at, updated_at, title}` (epoch seconds) |
| `POST /runtime/{id}/cancel` | Stop the running execution; 400 `no_active_execution` if none |

Execute response: `id`, `object`, `status`, `created_at`, `completed_at`, `config`, `messages`, `execution_time`, `metadata{correlation_id, event_count, execution_id, usage}`. `messages` holds only what this run produced.

Failure answers: `500 {"error": {"type": "execution_error", "message": ...}}` (run failed or timed out), `403 account_disabled`, `404 not_found`.

### Passing variables at run time

If the agent's config declares `variables`, send their values in `inputs` on **each** execute call (there is no variables field on session creation):

```json
{"content": "Draft the reply.", "inputs": {"tone": "formal", "case_id": "C-1042"}}
```

Names not declared in the config are ignored; values are coerced to the declared type; values from earlier turns of the same session persist unless overridden; a required variable without value or default fails the first execute. Template syntax, defaults and the exact rules: `artaios-agent-builder/references/variables.md`.

## Files in a message

1. `POST /sessions/{id}/artifacts` as `multipart/form-data` with field `file` (optional `title`) -> artifact id and URL.
2. Reference it in `content` as a block `{"type": "file", "source": {"artifact_id": "<id>"}}` next to a text block `{"type": "text", "text": "..."}`. (Block field names beyond `type` and `source.artifact_id` were not verified here; check the schema.)
3. Related: `GET /sessions/{id}/artifacts/{artifact_id}/status`, `/url`, `/download`, `/preview`.

## Other resources (not needed for the page POC)

`knowledge-bases/`, `collections/`, `files/` (router resources; list/create/get/update/delete) and `/sessions/{id}/queued-messages`. See the public docs sections "Knowledge Bases", "Collections" and "Files".

## Quirks seen in the public docs (source wins)

- The docs show flat configs (`agent_type: llm_agent`, top-level `system_prompt`). The source validates a `SystemConfig` with an `agents` list; `llm_agent` is no longer an agent type. Use the shape in `artaios-agent-builder`.
- The docs say `agent_key` is derived from the agent name. In the source it is a random UUID generated on create.
- The docs example for PATCH sends a partial `system_config`. The source treats it as the new full config (it becomes a new version), so send the whole config.
- `from-agent` answers 201 (docs example implies 200).
