# MCP server

Interview Dojo includes a [Model Context Protocol](https://modelcontextprotocol.io) server. With it, an AI assistant (Claude Desktop, Claude Code, any MCP client) can run a mock interview with you in its own chat, search the question bank, and read your progress.

```
AI assistant ──MCP (stdio)──> dojo.mcp_server ──HTTPS + JWT──> Interview Dojo API ──> agents, database
```

The server is a **thin client of the REST API**. It doesn't touch the database or the LLM; it logs in as you and calls the same endpoints as the web app. Authentication, ownership checks, validation and the evaluator guard all apply unchanged. When the access token expires, it is refreshed (or the server logs in again) without interrupting the conversation.

## Tools

| Tool | Does | Read-only |
|---|---|---|
| `list_interview_options` | role templates, your analyzed CVs and job offers | yes |
| `start_interview` | starts an interview (template or CV and offer, topics, type, difficulty, language, practice or realistic mode), returns the first question | |
| `answer_question` | submits **your** answer, returns the score, the feedback and the next question | |
| `get_interview` | the transcript, with scores and feedback | yes |
| `list_interviews` | your interviews | yes |
| `get_report` | the final report (generated on the first request, then stored) | |
| `search_questions` | semantic search in the question bank, with the key points of a good answer | yes |
| `get_progress` | your level per skill and per criterion | yes |
| `get_review_plan` | skills due for review, practice questions, settings for a review interview | yes |

There is also a **prompt**, `mock_interview(role, language)`. It tells the assistant to run the interview one question at a time and to **never answer for you**: your answer is submitted exactly as you wrote it. The server instructions say the same.

Tool results are trimmed to what the assistant needs, because every token goes into its context. Read-only tools are annotated, so clients can call them without asking for confirmation.

## Setup

The API must be running (see the main README). The server reads three environment variables:

| Variable | Default |
|---|---|
| `DOJO_API_URL` | `http://localhost:8000/api/v1` |
| `DOJO_EMAIL` | your Interview Dojo account |
| `DOJO_PASSWORD` | its password |

The credentials stay in your MCP client's configuration and are only sent to the Dojo API. They never appear in a tool result.

**Claude Code**

```bash
claude mcp add interview-dojo -e DOJO_EMAIL=you@example.com -e DOJO_PASSWORD=... \
  -- uv --directory /path/to/interview-dojo/backend run python -m dojo.mcp_server
```

**Claude Desktop** (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "interview-dojo": {
      "command": "uv",
      "args": ["--directory", "/path/to/interview-dojo/backend", "run", "python", "-m", "dojo.mcp_server"],
      "env": { "DOJO_EMAIL": "you@example.com", "DOJO_PASSWORD": "..." }
    }
  }
}
```

Then ask, for example: *"Run a mock interview for a junior backend developer role"*, or *"Which of my skills are due for review?"*

## Tests

`tests/test_mcp_server.py` drives the server with the SDK's MCP client. The server's HTTP calls go into the FastAPI test app: real routes, real auth, the test database, fake agents. The tests cover:

- a full interview (follow-up, completion, report generated once);
- progress and the review plan;
- search;
- token refresh;
- API errors turned into tool errors;
- wrong credentials, never echoed.

It was also tested live over stdio against the real API and Ollama. A question was asked; the answer was scored 3.5 with three tips (about 14 s); then came the report and the progress, with RAG, Evaluation and LLMs tagged.
