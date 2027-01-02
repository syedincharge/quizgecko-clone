# Study Workspace — web client

A React front end for the quizgecko-clone API: add material, generate a quiz
or a mind map from it, and ask it questions.

## Running it

The API must be running first (`docker compose up -d`, then
`uv run uvicorn quizgecko.api.main:app --port 8000` from the repository root).

```bash
npm install
npm run dev          # http://localhost:5173
```

Vite proxies `/api` to `http://localhost:8000`, so the browser only ever talks
to one origin and **the API needs no CORS configuration**. Point it somewhere
else with `VITE_API_TARGET=http://host:port npm run dev`.

```bash
npm run build        # typecheck and bundle into dist/
npm run lint
```

## How it is put together

| Path | What is there |
|---|---|
| `src/lib/api.ts` | every endpoint, typed, and `ApiError` carrying the status |
| `src/lib/session.ts` | the workspace token, in localStorage |
| `src/pages/Start.tsx` | create a workspace, or resume one with its token |
| `src/pages/Library.tsx` | upload a file or add a link |
| `src/pages/Study.tsx` | generate, then the quiz and mind map tabs |
| `src/components/QuizPlayer.tsx` | answering, grading, explanations, citations |
| `src/components/MindMapView.tsx` | Mermaid, loaded only when that tab opens |
| `src/pages/Chat.tsx` | questions, answers, and the passages each came from |
| `src/pages/Files.tsx` | attachments, and a copy of the workspace token |

A workspace is held by a bearer token the API issues once and never shows
again. It lives in this browser's localStorage, so clearing site data loses
the workspace: the Files page shows it so it can be copied somewhere safe.

A 404 from `/api/quiz` or `/api/mind-map` means "not generated yet" and is
drawn as an empty state, not an error. Those two requests appear as 404s in
the browser console before anything has been generated; that is expected.
