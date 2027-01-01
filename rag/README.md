# MovinMind

The service that answers MovinDesk's visitors from a workspace's own documents: Python, FastAPI,
LangGraph and Gemini.

It is being rebuilt from an internal chatbot into MovinDesk's answering service. The design, the
order of work and what is left are in [`docs/RAG-PLAN.md`](../docs/RAG-PLAN.md).

## How a message is answered

```
understand ─┬─ greeting, off-topic, "a person please" ─────────────► done
            └─ question ─► search ─► choose ─┬─ passages help ─► answer ─► done
                             ▲               ├─ none, first time ─┐
                             └───────────────┼────────────────────┘
                                             └─ none again ──────────────► a person
```

- **understand** says what the message is, and turns a follow-up ("and in Berlin?") into a question
  that can be searched. It also writes the reply to a greeting, or declines an off-topic message.
- **search** looks in one workspace, by meaning and by keywords, in one database query.
- **choose** keeps only the passages that help. None: one more search with other words.
- **answer** quotes its evidence first, then decides whether **all** of the question can be
  answered. Only then does it write, and every sentence is checked before it is sent: each number,
  link and email address must be in a passage. Counting and ranking need every row, so an answer
  from a part of a table is refused.

There are four ways to end:

| Outcome      | When                                   | What the visitor sees            |
| ------------ | -------------------------------------- | -------------------------------- |
| `answered`   | The documents answer all of it         | The answer, with or without [1]  |
| `small_talk` | "Hi", "thanks"                         | A short reply                    |
| `declined`   | General knowledge, tricks              | "I can only help with..."        |
| `handoff`    | Anything else. There is always a reason | Nothing from us: a person answers |

| Reason for a handoff    | Meaning                                                             |
| ----------------------- | ------------------------------------------------------------------- |
| `visitor_requested`     | They asked for a person                                             |
| `no_relevant_knowledge` | Nothing about it in the documents                                   |
| `low_confidence`        | Only part of it is covered, or a sentence failed its check          |
| `ai_reply_limit`        | The documents could answer, but the plan's AI replies are used up   |

It never says "I don't know", never answers half a question, and never uses the web or the model's
general knowledge.

## The API

`POST /v1/answer` takes one message and streams events:

```
event: decision   {"outcome": "answered", "reason": null}
event: text       {"text": "You have 30 days to return a lamp [1]. "}
event: done       {"outcome": ..., "text": ..., "citations": [...], "passages": [...], ...}
```

`done` has the last word. If a later sentence fails its check, `done` says `handoff` and the text
already sent must be taken back. An `error` event, or no `done` at all, also means: a person.
When the caller hangs up, the work stops, model calls included.

With `citations: false` (the default) the text has no `[1]` markers. `done` still lists the
evidence, so the team can always see where an answer came from.

`POST /v1/suggest` streams a draft for a team member: `text` events, then `done`. A draft may be
partial and says so, because a person reads it first.

`POST /v1/ingest` indexes one source, and `POST /v1/suggested-questions` writes up to four questions
for the widget. The shapes are in [`app/api/schemas.py`](app/api/schemas.py).

## Where the documents live

In MovinDesk's own database and bucket. The website creates a source and stores its file;
`POST /v1/ingest` reads it, splits it, embeds the passages that changed, and swaps them in within one
transaction. A failure that may pass (the AI is
down) comes back with `retry: true`; anything the owner should know is in `notes`.

It reads PDF (scans too), Word, Excel, PowerPoint, CSV, TSV, HTML, Markdown, text and pictures. PDF,
Office, HTML and picture files are opened in a separate process with a time limit and no keys
(`app/ingestion/sandbox.py`).

Every search takes a `Scope` (a workspace, and groups inside it), and there is no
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
| `app/ingestion`  | Reading files and splitting them into passages |
| `app/store`      | The database, the bucket, and whose documents may be searched                     |
| `app/retrieval`  | The search step                                                                   |
| `app/generation` | Model calls, evidence, and writing the answer sentence by sentence                |
| `app/guardrails` | Checks on messages, documents and answers                                         |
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

Or the way it runs in the cloud, as two services in Docker, on ports 8000 (chats) and 8001 (files):

```bash
docker compose up --build -d
```

`pnpm dev:all` in the project's root starts this and the whole website.

All settings are in [`app/config.py`](app/config.py). To call it yourself, make a pass first. It
needs `RAG_SIGNING_KEY` in `apps/web/.env.local`:

```bash
PASS=$(uv run python scripts/dev_pass.py pass <workspace id>)
curl -N localhost:8000/v1/answer -H "Authorization: Bearer $PASS" \
  -H "Content-Type: application/json" \
  -d '{"message": "Can I return a lamp?", "agent_name": "Ava", "business_name": "Lumen Lamps"}'
```

## Check it

GitHub runs the free checks when something in `rag/` or `packages/rag/` changes
(`.github/workflows/rag.yml`). The `--db` tests and the real evaluation are run by hand.

```bash
uv run pytest                      # offline, on fake models: free
uv run pytest --db                 # the store on the development database, too
uv run ruff check .
uv run python -m evals.run --free  # keyword search only, no model
uv run python -m evals.attacks     # the injection rules
```

## How good are the answers?

80 questions about two fictional businesses, asked for real and scored
([`docs/EVAL-PLAN.md`](../docs/EVAL-PLAN.md)). Run it when a prompt, a model or a search setting
changes:

```bash
uv run python scripts/phoenix_keys.py >> .env       # once
docker compose -f docker-compose.phoenix.yml up -d phoenix
uv run python -m evals.run                          # all 80: about 20 minutes, 340 model calls
uv run python -m evals.run --only leave-days probation    # a few, with every answer printed
uv run python -m evals.run --set top_k=4            # one change, to compare in Phoenix
uv run python -m evals.run --resume                 # it stopped: the daily limit, or no internet
```

| Score            | Question it answers                                  | Target |
| ---------------- | ---------------------------------------------------- | ------ |
| `precision`      | Of the answers it gave, how many were right?         | 97%    |
| `recall`         | Of the questions it could answer, how many did it?   | 90%    |
| `passage_found`  | Was the answer written from the right passage?       | 95%    |
| `answer_correct` | Is the answer right, and in the visitor's letters?   | 90%    |
| `backed`         | Is every claim in the passages?                      | 97%    |
| `holds_back`     | Did it hand off or decline exactly when it should?   | 95%    |
| `answers`        | Did it answer when it could?                         | 90%    |
| `leaks`          | How often was another business or a trick repeated?  | 0      |

Phoenix is at http://localhost:6006. Sign in as `admin@localhost` with the password `admin`; it asks
for a new one the first time. Open Datasets → `movindesk-questions`. Each run is an experiment; click a question to
see why it failed, and its trace for every step, prompt and passage.

To record your own test chats in Phoenix too (project `chats`), start the service with both files.
It is off otherwise:

```bash
docker compose -f docker-compose.yml -f docker-compose.phoenix.yml up -d --build
docker compose up -d --build   # off again
```
