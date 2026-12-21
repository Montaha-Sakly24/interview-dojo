# Interview Dojo — frontend

Next.js 16 (App Router) + TypeScript + Tailwind CSS. It talks to the FastAPI backend over its REST API.

```bash
cp .env.example .env.local   # NEXT_PUBLIC_API_URL, default http://localhost:8000/api/v1
npm install
npm run dev                  # http://localhost:3000
```

The backend must be running (`cd ../backend && uv run uvicorn dojo.main:app --port 8000`), with Ollama for the AI parts.

## Structure

```
src/
├── app/
│   ├── page.tsx                 landing page
│   ├── (auth)/login, register   public pages
│   └── (app)/                   signed-in pages (AppShell layout guards them)
│       ├── dashboard/           stats, progress chart, interview list
│       ├── documents/           upload + analyze CVs
│       ├── job-offers/          create + analyze job offers
│       └── interviews/
│           ├── new/             pick CV, offer and number of topics
│           └── [id]/            chat with the agents; [id]/report: final report
├── components/                  UI kit, app shell, SVG progress chart
└── lib/
    ├── api.ts                   typed fetch client: auth header, token refresh, error mapping
    ├── auth.tsx                 AuthProvider / useAuth
    └── types.ts                 mirrors the backend's Pydantic schemas
```

## Design choices

- **Client-rendered pages calling the API directly.** The backend is the single source of truth and already does auth, validation and errors; the frontend stays a thin client.
- **JWT access + refresh tokens.** On a 401 the client refreshes once (shared by concurrent requests) and retries. Tokens are kept in `localStorage` for simplicity; the production-grade alternative is an httpOnly cookie set by the backend, which protects them from XSS.
- **Double submits are harmless:** every answer carries the question's `position`, and the API rejects a stale one with 409.
- **The progress chart is plain SVG**, no chart library: one series, hover tooltip, and a table view for accessibility.
