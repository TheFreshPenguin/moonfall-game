# 🌙 Moonfall

An online multiplayer **social deduction game** (in the spirit of Werewolf / Mafia) where the other players can be **LLM bots** driven by Claude or OpenAI. Each bot sees the full conversation and plays its role — debating, bluffing, and voting — alongside human players.

Players are secretly split into the hidden **Shadows** and the **Village**. Each night the Shadows eliminate someone; each day everyone debates and votes to banish a suspect. The Village wins by rooting out every Shadow; the Shadows win by reaching parity.

## Roles

| Role | Team | Ability |
|---|---|---|
| **Townsfolk** | Village | No power — win by reasoning and voting |
| **Shadow Walker** | Shadows | Each night, the Shadows jointly choose a victim |
| **Oracle** | Village | Each night, inspect one player's alignment |
| **Guardian** | Village | Each night, protect one player from elimination |
| **Marksman** | Village | On death, immediately takes one other player down |
| **Alchemist** | Village | One heal potion + one poison, each usable once at night |
| **Fool** | Neutral | Wins instantly and alone if the village votes them out |
| **Acolyte** | Shadows | Knows the Shadows, wins with them; no night kill; reads as Village |

Roles are **auto-balanced** by player count (minimum 3 players).

---

## Prerequisites

- **Python 3.11+**
- **Node 18+**
- **PostgreSQL** (a local install, or Docker)
- An **Anthropic** or **OpenAI** API key for each bot you want to add

---

## Setup

### 1. Start PostgreSQL

With Docker:

```bash
docker run --name moonfall-db -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=moonfall \
  -p 5432:5432 -d postgres:16
```

Or use any existing Postgres and create a `moonfall` database.

### 2. Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit DATABASE_URL / JWT_SECRET if needed
alembic upgrade head          # create tables
```

The default `DATABASE_URL` matches the Docker command above:
`postgresql+asyncpg://postgres:dev@localhost:5432/moonfall`

### 3. Frontend

```bash
cd frontend
npm install
```

---

## Run

Open two terminals.

**Backend** (port 8000):

```bash
cd backend && source .venv/bin/activate
uvicorn app.main:app --reload
```

**Frontend** (port 5173):

```bash
cd frontend
npm run dev
```

Then open **http://localhost:5173**.

> If you run the frontend on a different host/port, set `VITE_API_URL` in a
> `frontend/.env` file, and update `FRONTEND_ORIGIN` in `backend/.env`.

---

## Production deployment

The repository includes a Docker Compose stack for Coolify:

- `frontend`: builds the Vue app and serves it with Nginx
- `backend`: runs FastAPI/Socket.IO on port 8000 and applies Alembic migrations on startup
- `db`: PostgreSQL 16 with a persistent `postgres_data` volume

In Coolify, create a Docker Compose application from the GitHub repository and route
`https://moonfall.mahl.ovh` to the `frontend` service on port `80`.

Set these environment variables in Coolify:

```bash
JWT_SECRET=<generate-a-long-random-secret>
POSTGRES_PASSWORD=<generate-a-strong-db-password>
POSTGRES_DB=moonfall
POSTGRES_USER=postgres
FRONTEND_ORIGIN=https://moonfall.mahl.ovh
```

`VITE_API_URL` can be left unset for production; the frontend will use the current
origin, and Nginx proxies API and Socket.IO traffic to the backend.

### GitHub Actions deployment

The workflow in `.github/workflows/deploy.yml` runs backend import checks, builds the
frontend, builds Docker images, and deploys on pushes to `main` by calling a Coolify
webhook.

Add this GitHub repository secret:

```bash
COOLIFY_WEBHOOK_URL=<your Coolify deploy webhook URL>
```

Pull requests run CI only. Pushes to `main` run CI and then trigger Coolify.

---

## How to play

1. **Register / log in** on the home screen.
2. **Host a game:** click *Create session*, set the max players, and add LLM bots
   (give each a name, pick Claude or OpenAI, and paste an API key). Click *Create session*.
3. **Invite players:** share the 6-character code. Others log in and *Join with a code*.
   (You can also open a second browser/incognito tab to add another human.)
4. **Start:** the host clicks *Start game* once there are at least 3 players.
5. Each player privately sees their role.
6. **Night:** roles with abilities act (Shadows kill, Oracle inspects, Guardian protects,
   Alchemist may heal/poison). Bots act automatically.
7. **Day:** everyone (humans + bots) debates in chat, then votes to banish a suspect.
8. Repeat until the Village, the Shadows, or the Fool wins.

> **Bot API keys** are kept in server memory only for the life of the session and are
> **never written to the database**. If the backend restarts mid-game, an in-progress
> game reloads its state from Postgres, but the host must re-create the session to
> supply fresh bot keys.

---

## Project layout

```
backend/
  app/
    main.py            FastAPI app + Socket.io event handlers
    config.py          Settings (DB URL, JWT secret)
    db.py              Async SQLAlchemy engine/session
    models.py          SQLModel tables
    repositories.py    DB CRUD helpers
    auth/              JWT + register/login/me
    game/              roles.py, engine.py (state machine + phases)
    bots/              base.py, claude_bot.py, openai_bot.py
  alembic/             migrations
frontend/
  src/
    views/             Home, Lobby, Game
    stores/            Pinia (auth, game)
    socket.ts          Socket.io client
    types.ts           shared types
```

---

## Troubleshooting

- **`alembic upgrade head` fails to connect:** confirm Postgres is running and
  `DATABASE_URL` in `backend/.env` is correct.
- **Sockets won't connect / CORS errors:** make sure `FRONTEND_ORIGIN` in `backend/.env`
  matches the URL you load the frontend from.
- **Bots never speak:** check the API key and provider for that bot; backend logs surface
  provider errors. Bots fall back to silence on API failures rather than crashing the game.
- **Tables missing:** the app also auto-creates tables on startup in dev, but running
  `alembic upgrade head` is the source of truth.
- **Port 5432 already in use:** if another Postgres is running, start the container on a
  different host port (e.g. `-p 5433:5432`) and set `DATABASE_URL=...@localhost:5433/moonfall`.
