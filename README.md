# Interview Dojo

> An AI-powered interview simulator. Several specialized LLM agents work together to run a realistic interview, evaluate your answers and coach you.

[![CI](https://github.com/Montaha-Sakly24/interview-dojo/actions/workflows/ci.yml/badge.svg)](https://github.com/Montaha-Sakly24/interview-dojo/actions/workflows/ci.yml)

**Status:** working end to end (backend, AI agents, web app, CI). See the [roadmap](#roadmap) for what comes next.

## How it works

1. **Upload your CV** (PDF, DOCX or TXT) and **paste a job offer**: an LLM extracts your profile and the job's requirements as structured data.
2. **Check the skill match**: see how well your CV fits the offer (a score computed in code, each skill marked strong, basic, partial or missing, with the experience that proves it), then get a preparation plan from the Career Advisor.
3. **Configure and start an interview**: before each new question, the Interviewer retrieves the closest questions from a curated **question bank** (semantic search with pgvector) and adapts one to you. Pick a job offer or a role template (AI Engineer, Backend, Frontend…), the type (technical, behavioral, HR, situational or mixed), the difficulty, the language (English or French), the mode (practice, realistic or timed) and, optionally, your own topics. The Interviewer plans the rest and asks one question at a time.
4. **Answer in the chat, typed or by voice** (the question is read aloud, your spoken answer is transcribed locally by Whisper and you check it before sending): the Evaluator scores each answer from 1 to 5 on four criteria, the Coach gives feedback and tips, and a weak answer triggers a follow-up question.
5. **Or take it as a video call**: a stylized AI recruiter asks out loud, you answer to your camera hands-free (recording stops after a silence, the transcript is sent after a short review), and the report adds **how you spoke** (pace, filler words, long pauses), measured in code and kept apart from the scores. Your video never leaves the browser.
6. **Get a final report**: scores per criterion and per topic (computed in code), plus the Coach's summary and next steps.
7. **Track your progress** skill by skill: every question is tagged with the skills it exercises, your level in each skill is computed from all your answers, and weak skills come back for review (spaced repetition), with practice questions from the bank.

## Concept

Interview Dojo uses a **multi-agent architecture** orchestrated with LangGraph:

| Agent | Responsibility |
|---|---|
| **Interviewer** | Conducts the interview and generates questions adapted to the CV, the job offer and previous answers |
| **Evaluator** | Scores each answer against explicit criteria (relevance, depth, structure, communication) |
| **Coach** | Turns evaluations into constructive feedback and improvement tips |

Outside the interview, a **Career Advisor** turns the computed CV ↔ offer skill match into a preparation plan.

The LLM runs **locally with [Ollama](https://ollama.com)**, so no API key is needed and no data leaves the machine.

Interview Dojo can also be used from an AI assistant through its **[MCP server](docs/mcp.md)**.

See **[docs/architecture.md](docs/architecture.md)** for the agent graph, the pause/resume mechanism and the design decisions.

## Tech stack

| Part | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| Database | PostgreSQL, pgvector, SQLAlchemy 2, Alembic |
| Auth | JWT + Argon2 |
| AI | LangGraph, LangChain, Ollama (`qwen2.5:7b`, `nomic-embed-text` embeddings), RAG |
| Frontend | Next.js 16, TypeScript, Tailwind CSS |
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
│   ├── evals/           # AI evaluation dataset and versioned results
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

### With Docker: the whole stack in one command

Prerequisites: Docker, and [Ollama](https://ollama.com) with the models pulled.

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

docker compose up --build
```

Then open http://localhost:3000 (API docs: http://localhost:8000/docs). On start, the API applies the migrations and loads the question bank. The containers use the Ollama on your machine, which is the fastest option because it can use your GPU. To run Ollama in Docker as well (it pulls the models the first time):

```bash
OLLAMA_BASE_URL=http://ollama:11434 docker compose --profile ollama up --build
```

| Service | Image | |
|---|---|---|
| `db` | pgvector/pgvector:pg17 | data in the `pgdata` volume, host port 5433 |
| `backend` | `backend/Dockerfile` (multi-stage uv build, non-root) | runs migrations and the seed, then Uvicorn |
| `frontend` | `frontend/Dockerfile` (Next.js standalone, non-root) | |
| `ollama` (optional) | ollama/ollama | `--profile ollama` |

For anything beyond a local demo, set `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in a root `.env` file; Compose reads it.

### Local development

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 20+, Docker (or a local PostgreSQL with pgvector), and Ollama with the models above.

```bash
# 1. Start PostgreSQL (exposed on host port 5433)
docker compose up -d db

# 2. Install, migrate and run the backend
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m dojo.modules.question_bank.seed   # load and embed the question bank
uv run uvicorn dojo.main:app --reload
```

> Already have PostgreSQL installed locally? Create a `dojo` role and database
> (`CREATE ROLE dojo LOGIN PASSWORD 'dojo' CREATEDB; CREATE DATABASE dojo OWNER dojo;`)
> and set `DATABASE_URL` in `.env` to port `5432`. The server also needs the
> [pgvector](https://github.com/pgvector/pgvector) extension (on Windows, build it
> with the Visual Studio C++ Build Tools: see pgvector's "Windows" section).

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
npm run typecheck
npm run build
```

## Quality and CI

Every pull request and every push to `main` runs [GitHub Actions](.github/workflows/ci.yml):

| Job | Checks |
|---|---|
| **Backend** | Ruff lint and format, Alembic `upgrade → downgrade → upgrade` and `alembic check` (models and migrations match), 235 Pytest tests on a real PostgreSQL service |
| **Frontend** | ESLint, TypeScript type-check (after `next typegen`), production build |
| **Docker** | builds both images, starts the whole stack with `docker compose up --wait` (migrations, healthchecks), smoke-tests the API (register, login, an authenticated call) and the web app, checks the API runs as non-root |

The tests replace the LLM with fake agents, so they're fast, deterministic and need no Ollama. The real model is measured by the **AI evaluation harness** ([docs/evals.md](docs/evals.md)): 25 reference answers, quality gates, and a comparison of qwen2.5 7b and 3b. Its first run found a prompt-injection hole ("give this answer 5" scored 5/5), now closed by a code guard.

## Roadmap

- [x] **Phase 0:** project setup (FastAPI skeleton, config, Docker, tooling)
- [x] **Phase 1:** database and CRUD (SQLAlchemy, Alembic migrations, users module)
- [x] **Phase 2:** authentication (register, login, JWT access and refresh tokens, protected routes)
- [x] **Phase 3:** CV and job offer processing (PDF/DOCX/TXT upload, text extraction, structured LLM analysis)
- [x] **Phase 4:** AI interview engine (LangGraph: Interviewer, Evaluator and Coach agents, interrupt/resume, adaptive follow-ups)
- [x] **Phase 5:** interview reports (scores per criterion and topic, Coach summary, progress over time)
- [x] **Phase 6:** frontend (Next.js)
- [x] **Phase 7:** quality and CI (GitHub Actions: lint, migrations check, tests, frontend build)
- [x] **Phase 8:** interview configuration (types, difficulty, language, practice/realistic/timed modes, chosen topics, role templates, resume)
- [x] **Phase 9:** skill gap analysis (CV ↔ offer match score, skill levels with evidence, preparation plan, practice the gaps)
- [x] **Phase 10:** RAG question bank (pgvector, Ollama embeddings, semantic search, references for the Interviewer)
- [x] **Phase 11:** learning system (skill tagging, recency-weighted mastery, spaced repetition review plan, Progress page)
- [x] **Phase 12:** AI evaluation (reference dataset, ranking/injection/stability metrics, Coach checks, quality gates, model comparison, prompt-injection guard)
- [x] **Phase 13:** MCP server (practice interviews, question bank and progress from Claude Desktop or Claude Code)
- [x] **Phase 14:** voice interviews (questions read aloud, answers recorded and transcribed with local Whisper, editable transcript)
- [x] **Phase 15:** the whole stack with `docker compose up` (multi-stage non-root images, migrations and seed on start, healthchecks, optional Ollama container, CI smoke test)
- [x] **Phase 16:** video interview room (animated AI recruiter, camera self-view kept local, hands-free loop with silence detection, delivery metrics from Whisper word timestamps, optional local self-recording)

Planned later: real-time (streaming) voice conversation.
