---
name: artaios-api
description: Call the Artaios REST API (https://api.artaios.ai) with an API key - authenticate, create sessions from an agent, run messages synchronously, read messages and status, cancel runs, and use public agents from a browser page via agent_key plus a registered origin. Use when you must talk to Artaios agents over HTTP, test an agent, debug a 401/403/404/500 from the API, or need the exact endpoints, request fields and response shapes. Includes a stdlib-only Python helper (scripts/artaios.py).
---

# Artaios REST API

Artaios runs AI agents. Over REST you manage agents, open a **session** for an agent, send it a message with **execute**, and read the answer. This skill covers authentication, sessions and runtime. Creating agents is in the `artaios-agent-builder` skill; building a demo page is in `artaios-poc-page`.

Verified against the platform source (develop, 2026-12) and the public docs. Where they disagree, this skill follows the source and says so.

## Setup (what the human gives you)

You receive one thing: an **Artaios API key**. Use it only from a shell, never from a browser page, a file in git, or a chat message.

```bash
export ARTAIOS_API_KEY=...            # set by the human; never write it into a file
export ARTAIOS_BASE_URL=https://api.artaios.ai   # optional, this is the default
python3 scripts/artaios.py GET /api/v1/agent/    # smoke test: lists the key owner's agents
```

- Header on every request: `x-api-key: <key>`. (`Authorization: Bearer` is for logged-in users and not available to you.)
- The key acts as its owner, with the owner's rights. If the response says the account is "not eligible for API Access", the owner's plan lacks API access; tell the human.
- Never print the key, never put it into generated code, HTML, YAML, logs or commit messages. The helper script reads it from the environment and masks it in output.
- Live API reference (OpenAPI/Swagger, no key needed to read): `{base}/api/v1/docs/` and the schema at `{base}/api/v1/schema/`. Fetch the schema when you doubt a field.

## The helper script

`scripts/artaios.py` (Python 3.8+, no packages). Paths in this skill are relative to this skill's folder.

```bash
python3 scripts/artaios.py METHOD PATH [BODY]  [-q key=value ...] [--origin URL] [--timeout S] [--yaml-field NAME] [--raw]
# BODY is JSON text, @file.json, or - for stdin
python3 scripts/artaios.py POST /api/v1/agent/validate/ @config.json
echo '{"content":"Hello"}' | python3 scripts/artaios.py POST /api/v1/runtime/$SID/execute/ -
python3 scripts/artaios.py POST /api/v1/agent/$ID/import_yaml/ @agent.yaml --yaml-field yaml_content
```

`HTTP <status>` goes to stderr, the body to stdout, exit code 1 on HTTP errors. Use `--origin` only to test a public agent (see below): it sends no key.

## The core flow

1. **Session from an agent** (the agent must be visible to the key's owner):
   `GET /api/v1/sessions/from-agent/?agent_key=<agent_key>` -> `201`
   ```json
   {"success": true, "session_id": "...", "config_hash": "...", "agent_id": "<uuid>",
    "agent_name": "...", "version": "v3", "environment": null}
   ```
   Optional `version=v2` (pin a version) or `environment=test` (not both). `agent_key` is the agent's `agent_key` field (a UUID string), not its `id` and not its name. The session keeps the version it started with; open a new session after changing the agent.
2. **Execute** (synchronous, one answer, no streaming):
   `POST /api/v1/runtime/{session_id}/execute/` with `{"content": "..."}` -> `200`
   ```json
   {"id": "<session_id>", "object": "agent.session", "status": "completed",
    "messages": [{"role": "assistant", "content": "..."}],
    "execution_time": 12.3, "metadata": {"execution_id": "...", "usage": {}}}
   ```
   - The answer is the **last message with `role: "assistant"`** in `messages`. There is no top-level `response` field.
   - Optional body fields: `inputs` (object; fills the config's declared `variables`, readable in prompts as `{{ variables.key }}`; rules in `artaios-agent-builder/references/variables.md`), `correlation_id` (string), `timezone` (IANA name, e.g. `Europe/Berlin`). `content` may also be a list of content blocks (files: upload via `POST /api/v1/sessions/{id}/artifacts` first; see `references/endpoints.md`).
   - The call blocks until the run ends. The server stops waiting after a limit (default 120 seconds in the source; a deployment can change it) and answers `500` with `error.type = "execution_error"`. Keep button-style tasks well below that and set the client timeout above it.
   - Use **one run at a time per session**; start a second session for parallel work.
3. **Read back / control**: `GET /api/v1/runtime/{id}/messages/` (all messages, ascending), `GET /api/v1/runtime/{id}/status/`, `POST /api/v1/runtime/{id}/cancel/` (from a second connection while an execute is pending; `400 no_active_execution` otherwise).
4. **Clean up**: `DELETE /api/v1/sessions/{id}/`.

Full endpoint list with every field: `references/endpoints.md`.

## Hard limits of REST (design around them)

- **No streaming.** You see the finished run only.
- **No human approval (HITL).** A tool that pauses for approval suspends the run and REST cannot answer the card, so the call never completes properly. Only use agents whose tools need no approval (see `artaios-agent-builder`).
- Sessions created over REST run as the key's owner with the owner's connected accounts and knowledge.

## Errors

Two shapes exist; handle both.

```json
{"error": {"type": "validation_error", "message": "agent_key parameter is required", "param": "agent_key"}}   // sessions, runtime, validate
{"detail": "Authentication credentials were not provided."}                                                   // DRF default: auth failures, agents, 404s
{"valid": false, "message": "Invalid configuration: ...", "errors": [{"message": "..."}], "warnings": [], "suggestions": []}  // invalid agent config (400)
{"name": ["You already have an agent named ..."]}                                                             // field errors on agent create/update (400)
```

| Status | Typical cause |
|---|---|
| 400 | Bad body, missing `agent_key`, invalid config (read `errors[]`), `no_active_execution` |
| 401 or 403 | Authentication failed: missing, wrong or expired key; for public calls a wrong `agent_key`, a missing `Origin`, an origin not on the agent's list, or an agent that is not public. The public docs say 401; in the source most v1 routes lack a `WWW-Authenticate` challenge, which makes DRF answer 403 (not confirmed against the live API). Treat both as "auth failed" and read `detail`. |
| 403 | Not allowed (for example `is_public` set by a non-owner), a public call on a session that is not a visitor session, account disabled |
| 404 | Unknown agent_key/session/agent id, or not visible to this key |
| 409 | Delete refused because something still uses the object |
| 500 | `execution_error` (agent failed or timed out), `internal_error` |

Details and debugging steps: `references/errors.md`.

## Public agents (browser pages without a key)

A page in a browser must not hold an API key. Instead the owner publishes an agent (`is_public: true`) and registers the page's origin in `origin_url`; the page then calls **two endpoints** with `?agent_key=<agent_key>` and no key header:

- `GET {base}/api/v1/sessions/from-agent/?agent_key=KEY`
- `POST {base}/api/v1/runtime/{session_id}/execute/?agent_key=KEY`

The browser sends the `Origin` header itself. Rules (from `public_request_helper.py`, `origin_utils.py`, `cors_cache.py`):

- The agent must be `is_public` and have at least one `origin_url`; `origin_url` is a comma-separated list of URLs (max 500 characters).
- The request origin must match an entry on **host and port**; default ports (80/443) equal "no port"; a bare domain counts as https. A non-https origin is accepted only for `localhost`, `127.0.0.1`, `::1`.
- CORS answers follow the same list: an origin that is registered on the agent gets CORS headers, so cross-origin `fetch` from that page works with no extra setup. `file://` pages have origin `null` and **never** work; serve over `http://localhost:<port>`.
- Public calls work only on `from-agent` and `execute`. `messages`, `status` and `cancel` need an API key even though the public docs example suggests otherwise (the source removes public authentication from those routes).
- A visitor can only drive sessions that its own public entry created, cannot pin a `version` (use `environment` or omit), and cannot give an agent a sandbox.
- **Security:** a public agent runs as its **owner**, with the owner's tools, connections and knowledge. Publish only agents whose tools and knowledge are safe to expose to anyone who can reach the page. Read-only, approval-free tools only.

Test it from a shell without a browser: `python3 scripts/artaios.py GET /api/v1/sessions/from-agent/ -q agent_key=KEY --origin http://localhost:8090`.

More: `references/public-agents.md`.

## Not covered here

Streaming and approvals (WebSocket API, see the public docs), knowledge bases/files/collections endpoints (summarised in `references/endpoints.md`). Do not guess endpoints that are not listed here.
