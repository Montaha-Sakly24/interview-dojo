# Interview Dojo

> An AI-powered interview simulator. Several specialized LLM agents work together to run a realistic interview, evaluate your answers and coach you.

**Status:** in active development. See the [roadmap](#roadmap).

## Concept

Interview Dojo uses a **multi-agent architecture** orchestrated with LangGraph:

| Agent | Responsibility |
|---|---|
| **Interviewer** | Conducts the interview and generates questions adapted to the CV, the job offer and previous answers |
| **Evaluator** | Scores each answer against explicit criteria (relevance, depth, structure, communication) |
| **Coach** | Turns evaluations into constructive feedback and improvement tips |

The LLM runs **locally with [Ollama](https://ollama.com)**, so no API key is needed and no data leaves the machine.

See **[docs/architecture.md](docs/architecture.md)** for the agent graph, the pause/resume mechanism and the design decisions.

## Tech stack

| Part | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| Database | PostgreSQL, SQLAlchemy 2, Alembic |
| Auth | JWT + Argon2 |
| AI | LangGraph, LangChain, Ollama (`qwen2.5:7b`) |
| Frontend | Next.js + TypeScript |
| Tooling | uv, Ruff, Pytest, Docker, GitHub Actions |

## Project structure

```
interview-dojo/
├── backend/
│   ├── src/dojo/
│   │   ├── main.py          # FastAPI app factory
│   │   ├── core/            # config, database, security, exceptions
│   │   ├── api/v1/          # versioned HTTP routers
│   │   ├── modules/         # one folder per business domain
│   │   └── ai/              # LLM client, prompts, LangGraph agents
│   └── tests/
├── frontend/            # Next.js + TypeScript + Tailwind (see frontend/README.md)
├── docs/
└── docker-compose.yml
```

Each business module is split into layers so that HTTP, business logic and SQL stay apart:

```
modules/<name>/
├── router.py      # HTTP endpoints
├── schemas.py     # Pydantic request/response models
├── models.py      # SQLAlchemy tables
├── service.py     # business logic
└── repository.py  # database access
```

## Getting started

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 20+, Docker, and Ollama with the model pulled:

```bash
ollama pull qwen2.5:7b
```

Then:

```bash
# 1. Start PostgreSQL (exposed on host port 5433)
docker compose up -d db

# 2. Install, migrate and run the backend
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn dojo.main:app --reload
```

> Already have PostgreSQL installed locally? Create a `dojo` role and database
> (`CREATE ROLE dojo LOGIN PASSWORD 'dojo' CREATEDB; CREATE DATABASE dojo OWNER dojo;`)
> and set `DATABASE_URL` in `.env` to port `5432`.

The API docs are at http://localhost:8000/docs.

Then the web app, in a second terminal:

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev        # http://localhost:3000
```

Run the tests and the linter (tests use a separate `dojo_test` database, created automatically):

```bash
cd backend
uv run pytest
uv run ruff check .

cd ../frontend
npm run lint
npm run build
```

## Roadmap

- [x] **Phase 0:** project setup (FastAPI skeleton, config, Docker, tooling)
- [x] **Phase 1:** database and CRUD (SQLAlchemy, Alembic migrations, users module)
- [x] **Phase 2:** authentication (register, login, JWT access and refresh tokens, protected routes)
- [x] **Phase 3:** CV and job offer processing (PDF/DOCX/TXT upload, text extraction, structured LLM analysis)
- [x] **Phase 4:** AI interview engine (LangGraph: Interviewer, Evaluator and Coach agents, interrupt/resume, adaptive follow-ups)
- [x] **Phase 5:** interview reports (scores per criterion and topic, Coach summary, progress over time)
- [x] **Phase 6:** frontend (Next.js)
- [ ] **Phase 7:** quality and CI (tests, GitHub Actions, documentation)

Planned later: RAG over a question bank (embeddings + vector search), MCP tools, interview history and progress tracking.
