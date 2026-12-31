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
- **retrieve** searches by meaning and by keywords, and merges both rankings.
- **rerank** and **grade** keep only the passages that help. Nothing left: one more search, then
  "I don't know".
- **generate** answers from those passages only, with a citation and quote for each.
- **guard_output** removes secrets, images and links, and checks every number against the passages.

There is no web search and no answer from the model's general knowledge.

## Folders

| Folder           | What's in it                                                                      |
| ---------------- | --------------------------------------------------------------------------------- |
| `app/api`        | The HTTP API                                                                      |
| `app/graph`      | The steps above, and how they connect                                             |
| `app/ingestion`  | Reading files (PDF, Word, HTML, CSV, Markdown, text, pictures) and splitting them |
| `app/retrieval`  | Search, ranking and filters                                                       |
| `app/generation` | Model calls, citations and streaming                                              |
| `app/guardrails` | Checks on questions, documents and answers                                        |
| `app/auth`       | Users, tenants and what each may find                                             |
| `app/providers`  | Gemini, its errors, and the vector store                                          |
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
cp .env.example .env          # then put your GEMINI_API_KEY in .env
uv run uvicorn app.api.main:app --port 8000
```

Then open <http://localhost:8000/docs>. All settings are in [`app/config.py`](app/config.py).

## Check it

```bash
uv run pytest                      # offline, on fake models: free
uv run ruff check .
uv run python -m evals.run --free  # keyword search only, no model
uv run python -m evals.attacks     # the injection rules
uv run python -m evals.run         # real answers, judged: about 5 model calls per question
```
