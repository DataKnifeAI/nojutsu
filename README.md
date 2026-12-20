# Nojutsu

![Nojutsu household page](docs/assets/nojutsu-page.png)

**Nojutsu** is the main household site — personal projects, goals, house/ranch bills, and shared boards for the family.

[DockFire](https://github.com/DataKnifeAI/dockfire) is the sister site for services and health (homelab launcher, reachability, admin jump-ins). Nojutsu stays people-first; DockFire stays ops-first.

## Goals

- **Be the front door** — The household’s primary home center
- **Know what people are making** — Projects with owners, status, and links
- **Keep aims visible** — Goals with a finish date, checklist, and countdown
- **Show house and ranch bills** — Read-only due / paid / overdue from SimpleFIN
- **Share the toolkit** — Family tools and how-tos without hunting chat history
- **Hand off services** — Link out to DockFire when someone needs health or admin surfaces

## Status

Internal site: <https://nojutsu.dataknife.net/>  
GitHub: <https://github.com/DataKnifeAI/nojutsu>  
GitLab mirror: <https://gitlab.com/dk-raas/dkai/tools/nojutsu>

- **Catalog** — `site/catalog.json` (projects, goals, tools)
- **Bills** — `site/bills.json` (identities only; no dollar amounts)
- **People** — `site/members.json` (who can own or share items)
- **Local** — `http://127.0.0.1:8088/` (`./scripts/run-local.sh`)

## Related

| Project | Role |
|---------|------|
| [dockfire](https://github.com/DataKnifeAI/dockfire) | Sister site — home & homelab services / health |
| [pulseblade](https://github.com/DataKnifeAI/pulseblade) | Agent-first infra monitor |

## Run locally

```bash
./scripts/run-local.sh
# → http://127.0.0.1:8088/
```

Or: `docker compose up --build -d`

## Edit the household board

1. Add people in `site/members.json`
2. Add projects, goals, and tools in `site/catalog.json`
3. Add house/ranch bill identities (name, place, cadence, due day, match strings) in `site/bills.json` — never amounts
4. Refresh the browser

JSON is the source of truth for identities. Live amounts come from a one-replica overlay job that calls Deckprism (`http://deckprism.deckprism.svc.cluster.local/mcp`, bearer `deckprism-mcp` / `mcp-token`) and serves `/overlay/bills.json`. The overlay does not hold the SimpleFIN Access URL. Authentik ForwardAuth gates `/overlay`, `/bills.json`, and `/bills`; Projects, Goals, and Tools stay public. Local runs without that overlay show names with blank amounts.

Season themes follow the calendar. Auto uses the Sunday-to-Saturday week of each holiday, otherwise the current season: New Year, Valentine, St. Patrick, Easter, July 4, Halloween, Thanksgiving, Christmas, plus spring, summer, autumn, and winter. The Season menu can keep Auto, force a season or holiday, or return to Classic. Each holiday and season has its own moving trim and particles. New Year is fireworks. July 4 adds fireworks, stars, and waving flags. Easter has hopping bunnies. Halloween has bats and pumpkins. Snow falls for winter and Christmas.

Use the plus button on Projects or Goals to post an item with a complete-by date and checklist. The card shows a live countdown, and checking tasks updates progress. Posted items stay in that browser. Catalog projects and goals in `site/catalog.json` can include `due` and `tasks`.

## Deploy (prd-apps)

Pushes to `main` mirror to GitLab. GitLab CI then builds `harbor.dataknife.net/library/nojutsu`, applies `deploy/k8s/prod/nojutsu.yaml`, and rolls the `nojutsu` deployment.

Manual fallback:

```bash
TAG=$(git rev-parse --short HEAD)
docker build -t harbor.dataknife.net/library/nojutsu:$TAG -t harbor.dataknife.net/library/nojutsu:latest .
docker push harbor.dataknife.net/library/nojutsu:$TAG
docker push harbor.dataknife.net/library/nojutsu:latest
kubectl apply -f deploy/k8s/prod/nojutsu.yaml
kubectl -n nojutsu set image deployment/nojutsu web=harbor.dataknife.net/library/nojutsu:$TAG
kubectl -n nojutsu set image deployment/nojutsu-bills overlay=harbor.dataknife.net/library/nojutsu:$TAG
kubectl -n nojutsu rollout status deployment/nojutsu
kubectl -n nojutsu rollout status deployment/nojutsu-bills
```

Copy `harbor-registry-secret` into the `nojutsu` namespace before the first pull.

## License

Apache License 2.0 · DataKnifeAI
