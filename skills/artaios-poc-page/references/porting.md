# What arttac does when it turns the page into an Artaios app

You do not need to do any of this; it explains why the structure is fixed.

| Page part | Becomes, in the app |
|---|---|
| CONFIG | App settings (which agents, base URL is implicit) |
| ARTAIOS CLIENT (`runAgent`) | The signed-in Artaios connection: same call, authenticated as the user, no `agent_key` in the page. This is the only module that is replaced |
| ACTIONS (`id`, `label`, `description`, `input`, `output`, `apply`) | App functions. `id` is the function name, `description` is what the Artaios assistant reads when it decides to call the function, `output` is its result schema |
| STATE | The app's database / persisted app state; `SAMPLE_DATA` becomes seed data |
| VIEW (`render`) | Reused as is; the CSS variables map to the Artaios theme |
| Propose / Apply | A confirmed write: an approval card, executed as the signed-in user |

Consequences for how you write the page:

- Keep `input(state)` free of DOM reads and `apply(state, data)` pure, or the function cannot move into the app.
- Keep action ids stable and snake_case.
- Keep the page prompt to "task + data"; the role and rules belong in the agent's system prompt.
- Keep every change outside the page a proposal.
