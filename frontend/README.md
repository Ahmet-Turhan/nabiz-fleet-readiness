# NABIZ operations UI

React 19 + TypeScript + Vite, charts with visx. Talks to the FastAPI backend only (API-first).

```bash
# terminal 1, project root
uvicorn nabiz.api.main:app --app-dir src --port 8000
# terminal 2
cd frontend && npm install && npm run dev     # http://localhost:5173
```

In development `/api/*` is proxied to `http://127.0.0.1:8000` (`vite.config.ts`). Set `VITE_API_BASE` to point elsewhere.
The simulation day lives in the URL (`?day=N`), so every screen state can be linked. Design tokens: `src/styles/tokens.css`
(from the Phase 0 mockup in `docs/design/mockup`).
