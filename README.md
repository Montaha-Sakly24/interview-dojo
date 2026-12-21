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
├── frontend/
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

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker, and Ollama with the model pulled:

```bash
ollama pull qwen2.5:7b
```

Then:

```bash
# 1. Start PostgreSQL
docker compose up -d db

# 2. Run the backend
cd backend
cp .env.example .env
uv sync
uv run uvicorn dojo.main:app --reload
```

The API docs are at http://localhost:8000/docs.

Run the tests and the linter:

```bash
cd backend
uv run pytest
uv run ruff check .
```

## Roadmap

- [x] **Phase 0:** project setup (FastAPI skeleton, config, Docker, tooling)
- [ ] **Phase 1:** database and CRUD (SQLAlchemy, Alembic, core models)
- [ ] **Phase 2:** authentication (register, login, JWT, protected routes)
- [ ] **Phase 3:** CV and job offer processing (upload, text extraction, LLM analysis)
- [ ] **Phase 4:** AI interview engine (LangGraph: Interviewer, Evaluator and Coach agents)
- [ ] **Phase 5:** interview reports
- [ ] **Phase 6:** frontend (Next.js)
- [ ] **Phase 7:** quality and CI (tests, GitHub Actions, documentation)

Planned later: RAG over a question bank (embeddings + vector search), MCP tools, interview history and progress tracking.
