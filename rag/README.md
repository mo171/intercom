# MovinMind

The service that answers MovinDesk's visitors from a workspace's own documents: Python, FastAPI,
LangGraph and Gemini.

It is being rebuilt from an internal chatbot into MovinDesk's answering service. The design, the
order of work and what is left are in [`docs/RAG-PLAN.md`](../docs/RAG-PLAN.md).

## How a question is answered

```
START → guard_input → route ─┬─ chat ──────► chat ─────────────────────► guard_output → END
                             └─ documents ─► transform → retrieve → rerank → grade
                                                            ▲                  │
                                                            └──── retry ◄──────┤
                                                guard_output ◄─ generate ◄─────┘
```

- **guard_input** stops attempts to change the instructions, before any model call.
- **route** separates greetings from everything else. Everything else is looked up in the documents.
- **transform** turns a follow-up ("and in Berlin?") into a question that can be searched.
- **retrieve** searches one workspace by meaning and by keywords, in one database query.
- **rerank** and **grade** keep only the passages that help. Nothing left: one more search, then
  "I don't know".
- **generate** answers from those passages only, with a citation and quote for each.
- **guard_output** removes secrets, images and links, and checks every number against the passages.

There is no web search and no answer from the model's general knowledge.

## Where the documents live

In MovinDesk's own database and bucket. The website creates a source and stores its file;
`POST /ingest` reads it, splits it, embeds the passages that changed, and swaps them in within one
transaction. Every search takes a `Scope` (a workspace, and groups inside it), and there is no
search without one.

The service signs in as `rag_service`, which can use the `chunks` and `sources` tables and nothing
else. The website owns the tables and their migrations (`packages/db`).

## Who may call it

Only MovinDesk's website. Every request carries a pass that the website signs for it
(`packages/rag`): one workspace, one purpose, valid for 60 seconds. This service holds only the
public key, so it can check a pass but never make one. The workspace comes from the pass and from
nowhere else.

The database keeps the workspaces apart a second time: `rag_service` only sees the rows of the
workspace that the current transaction names.

## Folders

| Folder           | What's in it                                                                      |
| ---------------- | --------------------------------------------------------------------------------- |
| `app/api`        | The HTTP API                                                                      |
| `app/graph`      | The steps above, and how they connect                                             |
| `app/ingestion`  | Reading files (PDF, Word, HTML, CSV, Markdown, text, pictures) and splitting them |
| `app/store`      | The database, the bucket, and whose documents may be searched                     |
| `app/retrieval`  | The search step and the ranking                                                   |
| `app/generation` | Model calls, citations and streaming                                              |
| `app/guardrails` | Checks on questions, documents and answers                                        |
| `app/auth` | Checking passes |
| `app/providers`  | Gemini, and what its errors mean                                                  |
| `app/tools`      | Read-only SQL, parked for version 2                                               |
| `prompts`        | Every prompt, one file per version                                                |
| `evals`          | The question sets and the quality checks                                          |

`sections/` and `syllabus.md` are notes from the project this started as. They describe parts that
no longer exist.

## Run it

You need Python 3.11+, [uv](https://docs.astral.sh/uv/) and a free
[Gemini API key](https://aistudio.google.com/api-keys).

```bash
cd rag
uv sync
cp .env.example .env          # then fill it in
uv run uvicorn app.api.main:app --port 8000
```

All settings are in [`app/config.py`](app/config.py). To call it yourself, make a pass first. It
needs `RAG_SIGNING_KEY` in `apps/web/.env.local`:

```bash
PASS=$(uv run python scripts/dev_pass.py pass <workspace id>)
curl localhost:8000/chat -H "Authorization: Bearer $PASS" \
  -H "Content-Type: application/json" -d '{"message": "Can I return a lamp?"}'
```

## Check it

```bash
uv run pytest                      # offline, on fake models: free
uv run pytest --db                 # the store on the development database, too
uv run ruff check .
uv run python -m evals.run --free  # keyword search only, no model
uv run python -m evals.attacks     # the injection rules
uv run python -m evals.run         # real answers, judged: about 5 model calls per question
```
