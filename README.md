# JobPulse

[![CI](https://github.com/Suryanshu24052006/jobpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/Suryanshu24052006/jobpulse/actions/workflows/ci.yml)

**Find out when a cron job or website quietly stops working.**

### [Try the live demo](https://jobpulse-36r4.onrender.com)

Click **Try the demo**, no sign-up needed. It runs on a free plan that sleeps when nobody is using it, so the
first visit can take about a minute.

![Dashboard with one monitor down and four running](docs/dashboard.png)

## In 30 seconds

**The problem.** When a nightly backup breaks, nothing happens. No error page, no angry email. You find out
the day you need the backup.

**What JobPulse does.** Each job calls a private link when it finishes. If the call doesn't come, you get a
message on Slack or Discord. It watches websites too, and has a live dashboard and a public status page.

**Built with** React, TypeScript, Tailwind, FastAPI, PostgreSQL, Redis, Docker Compose, Nginx, Prometheus,
Grafana and GitHub Actions.

**Where to look in the code**

- **Slow websites don't hold anything up.** A scheduler decides what's due, and separate workers do the
  waiting. You can add workers with one flag. ([scheduler](backend/app/scheduler.py), [worker](backend/app/worker.py))
- **Two processes can't open the same incident twice.** Each one locks the monitor's row first.
  ([monitoring.py](backend/app/monitoring.py))
- **Users can't use it to poke around a private network.** It fetches addresses that strangers type in, so it
  blocks private ones, including hostnames that secretly point to them. ([outbound.py](backend/app/outbound.py))
- **The whole stack gets tested, not just functions.** CI starts everything in Docker and signs up, adds
  monitors and waits for a failure to be caught.
  ([smoke_test.py](scripts/smoke_test.py))

I wrote down the reasoning, and what I'd do differently, in [docs/design.md](docs/design.md).

## Run it

**On your machine.** You need Docker.

```bash
docker compose up --build
```

Open http://localhost:8080 and create an account. For a dashboard that already has some history, run this
in a second terminal. It prints a login you can use:

```bash
docker compose exec api python -m app.seed
```

**In the cloud.** If you don't have Docker, open the repo on GitHub and choose **Code → Codespaces →
Create codespace**. The whole stack starts there and opens in your browser.

## Try it in a minute

1. Click **Add monitor**, then **A scheduled job**.
2. Copy the first command and run it in a terminal. The page turns green while you watch.
3. Run the second command, the one ending in `/fail`. Now there's an incident.

In a real crontab it looks like this:

```
0 2 * * * ./backup.sh && curl -fsS https://your-domain/api/ping/<your-link>
```

## How it fits together

```mermaid
flowchart LR
    B[Browser] --> N[Nginx + React]
    J[Your cron job] -- ping --> N
    N -- /api --> A[FastAPI]
    A --> P[(PostgreSQL)]
    S[Scheduler] -- what is due? --> P
    S -- adds jobs --> R[(Redis)]
    R -- takes jobs --> W[Workers]
    W -- visit --> I[Websites]
    W -- alert --> D[Slack / Discord]
    W -- results --> P
    W -. something changed .-> R
    R -. live update .-> A
```

| Piece | Its one job | Where to look |
|---|---|---|
| React + TypeScript + Tailwind | What you see | `frontend/src` |
| Nginx | Serves the page and forwards `/api` | `frontend/nginx.conf` |
| FastAPI | Accounts, monitors, pings | `backend/app/routes` |
| PostgreSQL | Remembers everything | `backend/app/models.py` |
| Redis | Job queue, live updates, rate limits | `backend/app/jobs.py` |
| Scheduler | Every second, asks "what is due?" | `backend/app/scheduler.py` |
| Worker | Visits websites, sends alerts | `backend/app/worker.py` |
| Prometheus + Grafana | Charts about JobPulse itself | `monitoring/` |
| GitHub Actions | Tests every pull request and push to `main`, then starts the full stack and uses it | `.github/workflows/ci.yml` |

**New here? Read `backend/app/monitoring.py` first.** It's where a result becomes "up" or "down", and the
rest of the code exists to feed it.

## Useful commands

```bash
docker compose up --build --scale worker=3          # three workers
docker compose --profile metrics up --build         # adds Grafana at localhost:3000
python scripts/smoke_test.py http://localhost:8080  # tests a running copy from the outside
docker compose down                                 # stop (add -v to delete the data too)
```

The API docs are at http://localhost:8080/api/docs.

Settings live in [.env.example](.env.example), each with a short explanation. For example, `DEMO_MODE=true`
adds the "Try the demo" button.

## Work on the code

Start Redis (`docker run -p 6379:6379 redis:7-alpine`), then use one terminal for each of these. Without
other settings, the backend keeps its data in a local SQLite file.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload     # terminal 1
python -m app.scheduler           # terminal 2
METRICS_PORT=9101 python -m app.worker   # terminal 3
```

In PowerShell, the last line is `$env:METRICS_PORT=9101; python -m app.worker`.

```bash
cd frontend
npm install
npm run dev                       # terminal 4
```

`pytest` runs the backend tests. They need neither Docker nor Redis. One
test about row locks is skipped on SQLite and runs on PostgreSQL in CI.

## Put it online

**For free, on Render.** Sign in to [Render](https://render.com) with GitHub, then click:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Suryanshu24052006/jobpulse)

It reads `render.yaml` and sets up the app, PostgreSQL and Redis. The free plan is fine for showing
JobPulse to people, but not for relying on it. The app sleeps after 15 minutes without visitors, and
nothing is checked while it sleeps. Render also deletes free databases after 30 days.

**On your own server.** Copy `.env.example` to `.env`, then set `JWT_SECRET` and `POSTGRES_PASSWORD`. Put it behind HTTPS and set
`COOKIE_SECURE=true`. If another proxy sits in front of Nginx, add these two lines to `nginx.conf` with that
proxy's address. Without them, all visitors share one rate limit.

```nginx
set_real_ip_from 10.0.0.1;
real_ip_header X-Forwarded-For;
```

## License

MIT
