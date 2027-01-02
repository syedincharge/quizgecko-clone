# Quizgecko Study — web client

A React front end for the quizgecko-clone API: add material, generate a quiz
or a mind map from it, and ask it questions.

![Overview](docs/screenshots/overview.png)

| | |
|---|---|
| ![Material](docs/screenshots/material.png) | ![Quiz](docs/screenshots/quiz.png) |
| ![Mind map](docs/screenshots/mind-map.png) | ![Chat](docs/screenshots/chat.png) |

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
| `src/pages/Start.tsx` | create a set, or resume one with its token |
| `src/pages/Overview.tsx` | the hero, what Nib has to say, and how far the set has got |
| `src/pages/Library.tsx` | Material: upload a file or add a link |
| `src/pages/Study.tsx` | generate, then the quiz or the mind map |
| `src/components/QuizPlayer.tsx` | answering, grading, explanations, citations |
| `src/components/MindMapView.tsx` | Mermaid, loaded only when that tab opens |
| `src/pages/Chat.tsx` | questions, answers, and the passages each came from |
| `src/pages/Files.tsx` | attachments, and a copy of the workspace token |

A set is held by a bearer token the API issues once and never shows again. It
lives in this browser's localStorage, so clearing site data loses the set: the
Files page shows the token so it can be copied somewhere safe.

**"My sets" is a browser-side list.** The API has no "list my workspaces" --
a token names exactly one workspace and nothing links two of them -- so the
sidebar lists the tokens this browser has seen. On another machine the list is
empty until each token is pasted in again.

A 404 from `/api/quiz` or `/api/mind-map` means "not generated yet" and is
drawn as an empty state, not an error. Those two requests appear as 404s in
the browser console before anything has been generated; that is expected.
