# Artaios skills

Agent skills that let a coding or artifact agent (Claude Code, Claude, or any agent that can read Markdown and run a shell) work with the Artaios platform using **only an Artaios API key**:

- create, validate, update, publish and test Artaios agents over the REST API;
- build a single-file proof-of-concept page that puts those agents behind buttons, structured so it can later be ported into an Artaios app.

| Skill | What it gives the agent |
|---|---|
| [`artaios-api`](skills/artaios-api/SKILL.md) | Authentication (`x-api-key`), sessions, synchronous execute, messages/status/cancel, public-agent access (`agent_key` plus registered origin), error handling, and a dependency-free helper script `scripts/artaios.py` |
| [`artaios-agent-builder`](skills/artaios-agent-builder/SKILL.md) | The agent config shape, validation before create, create/update/versions/YAML import, publishing with `origin_url`, tool and approval rules for REST, system prompts for button-style tasks, a worked example |
| [`artaios-poc-page`](skills/artaios-poc-page/SKILL.md) | The five-part structure of a POC page (CONFIG, ARTAIOS CLIENT, ACTIONS, STATE, VIEW), JSON-block answers, propose-then-apply, demo mode, handover package, a working template (`assets/poc-template.html`) and a checker script |

Each skill is a folder with a `SKILL.md` (YAML frontmatter `name` and `description`, then instructions), optional `references/` for details and `assets/` or `scripts/` for files.

## Quick start for a partner

1. Get an Artaios API key from the person who owns your Artaios account (Agent Studio settings). The account needs API access.
2. Put the skills where your agent reads them (below) and export the key in the shell your agent uses:
   ```bash
   export ARTAIOS_API_KEY=...        # never commit it, never put it in a page
   # optional: export ARTAIOS_BASE_URL=https://api.artaios.ai   (this is the default)
   ```
3. Ask your agent, for example: "Using the Artaios skills, create a read-only agent that classifies support tickets and answers with one JSON block, then test it."
4. Then: "Build the POC page for it with the artaios-poc-page skill." The agent starts from `assets/poc-template.html`, runs in `demoMode` first, and switches to the live agents once their `agent_key` values and your page origin (for example `http://localhost:8090`) are set.
5. Hand the result (`index.html`, `ACTIONS.md`, `AGENTS.md`, `README.md`) to arttac. It contains no keys.

The API key stays in your shell. The page only ever holds the `agent_key` of **public** agents.

## Install

**Claude Code**

```bash
git clone https://github.com/arttac-solutions/artaios-skills.git
# for one project:
mkdir -p .claude/skills && cp -r artaios-skills/skills/* .claude/skills/
# or for all projects (symlink keeps them updatable with git pull):
mkdir -p ~/.claude/skills && ln -s "$PWD"/artaios-skills/skills/* ~/.claude/skills/
```

**Other agents** (Claude on the web, Codex, Cursor, scripts): clone the repository and tell the agent to read `skills/<name>/SKILL.md` before the task; the files in `references/` are linked from there. Run the helper scripts with `python3` (3.8+, standard library only).

## Layout

```text
skills/
  artaios-api/
    SKILL.md
    scripts/artaios.py            helper CLI (stdlib only)
    references/{endpoints,errors,public-agents}.md
  artaios-agent-builder/
    SKILL.md
    references/{config-reference,prompts,worked-example}.md
  artaios-poc-page/
    SKILL.md
    assets/poc-template.html      complete working example, demoMode on
    scripts/check_page.py         static checks against the POC checklist
    references/{handover,porting}.md
```

## Accuracy

The skills were written against the platform source and the public docs. Where the public docs and the platform disagree, the skills follow the platform and say so (for example: the agent endpoint is `/api/v1/agent/`, `agent_type: llm_agent` no longer exists, `PATCH` replaces the whole `system_config`). Facts that could not be confirmed are marked as such inside the skills. If a call behaves differently from what a skill says, trust the live API (`/api/v1/docs/`) and report the difference.

## License

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
