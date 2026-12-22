# Architecture

## Overview

```mermaid
flowchart LR
    UI[Client / Next.js] -->|REST + JWT| API[FastAPI]
    API --> SVC[Services<br/>business rules]
    SVC --> REPO[Repositories<br/>SQL only]
    REPO --> DB[(PostgreSQL)]
    SVC --> ENGINE[Interview engine<br/>LangGraph]
    SVC --> ANALYZER[Document analyzer]
    ENGINE --> AGENTS[Interviewer · Evaluator · Coach]
    AGENTS --> LLM[Ollama<br/>qwen2.5:7b]
    ANALYZER --> LLM
    ENGINE -->|checkpoints| DB
```

Every business module (`users`, `documents`, `job_offers`, `interviews`) has the same layers:

| Layer | File | Responsibility |
|---|---|---|
| HTTP | `router.py` | Parse the request, call the service, shape the response |
| Validation | `schemas.py` | Pydantic models for input and output |
| Business logic | `service.py` | Rules, transactions, ownership checks |
| Data access | `repository.py` | SQLAlchemy queries only |
| Tables | `models.py` | SQLAlchemy ORM models |

Services raise domain errors (`NotFoundError`, `ConflictError`, `ServiceUnavailableError`...). One handler turns them into `{"error": {"code", "message"}}` with the right HTTP status, so services never import FastAPI.

## The interview engine (multi-agent workflow)

```mermaid
stateDiagram-v2
    [*] --> plan
    plan --> ask
    ask --> wait_for_answer
    wait_for_answer --> evaluate: candidate answers (resume)
    evaluate --> coach
    coach --> decide_next
    decide_next --> ask: follow-up or next topic
    decide_next --> [*]: all topics done

    note right of plan: Interviewer agent
    note right of ask: Interviewer agent
    note right of wait_for_answer: interrupt() pauses the graph
    note right of evaluate: Evaluator agent
    note right of coach: Coach agent
    note right of decide_next: plain code
```

### Three agents, one job each

| Agent | Input | Output (structured) | Temperature |
|---|---|---|---|
| **Interviewer** | CV profile, job requirements, recent transcript | `InterviewPlan` (topics), then one `Question` per turn | 0.7: varied questions |
| **Evaluator** | Job, question, answer | `Evaluation`: 4 scores (1-5), strengths, weaknesses, `needs_follow_up` | 0.0: consistent scoring |
| **Coach** | Question, answer, evaluation | `Feedback`: encouraging text + concrete tips | 0.3 |

Each agent has its own system prompt and output schema (`src/dojo/ai/interview/`). The output schema is sent to Ollama as a JSON schema, so the model can only produce valid JSON, which Pydantic then validates.

### Adaptive routing is code, not the LLM

`decide_next` asks a follow-up only when **all** of these are true:
1. the Evaluator set `needs_follow_up`,
2. the average score is below 3.5,
3. the current question is not already a follow-up (at most one per topic).

The model gives a signal; deterministic rules decide. The flow stays predictable and every branch is unit-tested (`tests/test_interview_graph.py`).

### Pause and resume across HTTP requests

1. `POST /interviews` runs the graph until `wait_for_answer` calls `interrupt()`. The question is returned to the client.
2. LangGraph's **PostgresSaver** stores the graph state in PostgreSQL, keyed by `thread_id = interview id`.
3. `POST /interviews/{id}/answers` resumes the graph with `Command(resume=answer)`. It runs evaluate → coach → decide_next → ask and pauses again.

Consequences:
- An interview survives a server restart, and any API worker can resume it.
- If Ollama fails midway, the checkpoint keeps the answer; a retry continues from the failed node.
- Two simultaneous answers are serialized with `SELECT ... FOR UPDATE` on the interview row. The client sends the question `position` it is answering, so a double submit gets `409` instead of answering the next question.

### Lesson learned: a self-deadlock

The first version created LangGraph's checkpoint tables lazily, on the first interview request. That request hung forever. `pg_stat_activity` showed why: `PostgresSaver.setup()` runs `CREATE INDEX CONCURRENTLY`, which waits for every transaction already open, including the request's own transaction (the new interview row wasn't committed yet). That transaction was waiting for `setup()` in turn. The fix: create the tables once in the app's startup hook, before any request can open a transaction.

### Two copies of the turns, on purpose

The graph checkpoint is LangGraph's internal format. After every step the service copies the turns (question, answer, evaluation, feedback) into the `interview_turns` table, which the API and the reports read. The product's data never depends on a library's private storage format.

## Reports

`POST /interviews/{id}/report` builds the final report of a completed interview in two parts:

1. **Numbers, in code** (`modules/reports/scoring.py`): average per criterion, per topic (follow-ups count toward their topic) and overall, plus the most frequent strengths and weaknesses. They're exact, reproducible and comparable across interviews.
2. **Narrative, by the Coach agent** (`ai/reports.py`): a summary, strengths, priority improvements and next steps. It receives the computed numbers and is told not to change them.

`GET /reports/progress` returns every reported interview's score over time, with average, best and trend, for the progress chart.

### Lesson learned: Alembic and tables it doesn't own

Autogenerate compares the models with the database. LangGraph's checkpoint tables aren't in our models, so the first `reports` migration contained `DROP TABLE checkpoints...`. In production that would have deleted every interview in progress. `alembic/env.py` now has an `include_object` hook that ignores tables our models don't define, and a test guards it.

## Frontend

The Next.js app is a thin client: every rule (auth, ownership, validation, scoring) lives in the API, so the UI can't bypass it.

- `lib/api.ts` adds the bearer token, refreshes it once on a 401 (one shared refresh for concurrent requests), and maps the API's error body to an `ApiError`.
- The `(app)` route group shares a layout that guards every signed-in page.
- Agent calls take 10-30 s, so the UI shows the answer immediately with a "the Evaluator is scoring…" state, and puts the text back if the call fails.
- Next.js 16 with Cache Components: pages are prerendered as static shells. Hooks that read the URL (`useParams`, `usePathname`) sit inside `<Suspense>`, and layouts always render their children so Next can validate every route.

## Testing strategy

| Layer | How it's tested |
|---|---|
| Pure logic (scoring, text clean-up, topic cleaning, file detection) | Unit tests, no DB |
| API (auth, ownership, status codes, error paths) | FastAPI `TestClient` on a real PostgreSQL test database; each test runs in a transaction that is rolled back |
| LangGraph engine | Real graph with **fake agents** and an in-memory checkpointer: routing, follow-ups, pause/resume, retry after a failure |
| LLM quality | Manual end-to-end runs with Ollama on a real CV; every issue found became a validator and a test |
| Migrations | CI runs upgrade, downgrade and `alembic check` on every PR |

Depending on `Protocol`s (`DocumentAnalyzer`, `InterviewAgents`, `ReportWriter`) instead of concrete LLM classes is what makes the fakes possible: FastAPI's dependency overrides swap them in tests.

## Security

- Passwords: Argon2. Auth: JWT access (30 min) + refresh (7 days) tokens with a `type` claim.
- Every query filters by owner in SQL; another user's resources return 404.
- Uploaded files are checked by magic bytes; max 5 MB.
- Prompt injection: CVs, job offers and answers are wrapped in tags and the agents are told to treat them as data.
