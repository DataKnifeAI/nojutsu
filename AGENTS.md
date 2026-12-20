# Agent instructions

Nojutsu: household home center for projects, goals, and family tools. DockFire is the sister services site.

Follow org defaults: https://github.com/DataKnifeAI/.github/blob/main/AGENTS.md
Shared skills: https://github.com/DataKnifeAI/agent-skills

Do not add vendor-only instruction files (`CLAUDE.md`, `.cursorrules`, Copilot
copies, Cursor `.mdc`).

- Catalog, members, and bill-identity JSON in `site/` are the household board source of truth.
- Do not commit secrets, tokens, live `secret.yaml`, SimpleFIN Access URLs, overlay amounts, or Deckprism MCP tokens.
- Bills amounts are Authentik-gated (`/overlay`, `/bills.json`, `/bills`). Do not make those paths public.
- Overlay is a Deckprism client (`deckprism.deckprism.svc`); do not GET SimpleFIN `/accounts` from `nojutsu-bills`.
