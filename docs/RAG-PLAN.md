# RAG plan

How the RAG in `rag/` becomes MovinDesk's answering service, and what changes on the website to match. Written December 31, 2026. Phases 0 to 5 and 7 to 10 are done on a developer's computer. Phase 6, the quality measurement, has its first results in [EVAL-PLAN.md](EVAL-PLAN.md).

Labels used below: **Checked** was run or read for this plan. **Target** is a goal we haven't measured.

## 1. What you decided

| Topic                                      | Decision                                                              |
| ------------------------------------------ | --------------------------------------------------------------------- |
| Database and files                         | One Neon database and one bucket, shared by the website and RAG       |
| Web search                                 | Removed                                                               |
| General knowledge                          | Removed. Off-topic questions are declined                             |
| Doesn't know                               | Hands off to a person                                                 |
| Knows only part                            | Hands off to a person                                                 |
| RAG's own sign-in                          | Removed. The website proves which workspace is asking                 |
| SQL                                        | Version 2                                                             |
| Branches or departments inside a workspace | Version 2, with the groundwork laid now                               |
| Citations                                  | An on/off setting per workspace                                       |
| File types                                 | More than PDF and text                                                |
| Hosting                                    | Docker on Google Cloud, called through an API endpoint                |
| AI models                                  | Free Gemini for both chat and embeddings. Nothing to host or download |
| Row rules for the RAG's database user      | Yes                                                                   |
| Always-warm server                         | Off for now, on for the day of a demo                                 |
| LangChain and LangGraph                    | Kept, as the core of the RAG                                          |
| Order                                      | RAG first, website second                                             |

## 2. What the checks showed

1. **Checked: the RAG reads many formats.** All six sample files (PDF, Word, HTML, CSV, two Markdown) were indexed, and each of six test questions had the right file among its top three results. It uses hybrid search: meaning plus keywords. The test used stand-in embeddings, because there is no AI credit yet.
2. **Checked: it doesn't read everything.** Excel, PowerPoint, TSV, JSON and old `.doc`/`.xls` files are refused.
3. **Checked: CSV handling has bugs.** Files saved by Excel in a Windows encoding crash. Semicolon files, common in Europe, turn into one broken column. Every row becomes its own chunk, so a 6.7 MB file became 200,000 chunks.
4. **Checked: scanned PDFs return no text** unless the vision model is on. That model is told to stop at 250 words, so a full scanned page would be cut short.
5. **Checked: editing a document leaves the old fact searchable** in keyword search.
6. **Checked: keyword search alone finds 84% of the test set** (21 of 25). The four misses are synonyms such as "PTO". Meaning-based search should catch those, but **the full answer quality has never been recorded**: that baseline is empty. The design is good. The quality is unproven until we measure it.
7. **Checked: the RAG's model is about to stop.** `gpt-4o-mini` and `gpt-4o` shut down on January 14, 2027. We're replacing them with Gemini anyway.
8. **Checked: your Neon AI gateway lists no OpenAI models**, but the website is set to use two (`gpt-5-4-nano` and `gpt-5-6-terra`). It does list the embedding model. So the website's agent may fail even after you add credits.
9. **Checked: the dev database has no sources and no chunks.** Changing how they're stored needs no data migration.
10. **Checked: `rag/` has never been committed.** Anything deleted from it now is gone for good.

## 3. The design

The website stays in charge of people, chats, files and money. The RAG does all the AI work and nothing else.

```mermaid
flowchart LR
  V[Visitor's widget] --> W[Website on Vercel]
  D[Team dashboard] --> W
  W -- "signed 60-second pass" --> A["rag-api<br/>Cloud Run, Singapore"]
  A -- "decision, then text" --> W
  W --> L[Live channel] --> V
  W -- upload --> B[(Neon bucket)]
  B -- new file --> J[Neon jobs function]
  J -- signed pass --> I["rag-ingest<br/>Cloud Run, Singapore"]
  I --> B
  I --> N[(Neon Postgres)]
  A -- "chunks only" --> N
  W -- everything --> N
```

| Owned by the website                       | Owned by the RAG                                |
| ------------------------------------------ | ----------------------------------------------- |
| Accounts, teams, visitors, allowed domains | Reading files, splitting, embedding             |
| Conversations, messages, states, handoffs  | Sorting the message (question, small talk, ...) |
| Plans, AI reply counting, Kinde            | Searching and choosing passages                 |
| Sources: name, status, storage key         | Writing and checking the answer and citations   |
| **All database migrations**                | Drafts for the team, and suggested questions    |

**One image, two services.** `rag-api` answers chats. `rag-ingest` reads files. A heavy PDF then can't slow a live chat. Same code, different start command.

**All AI moves into the RAG.** The website ends up with no AI keys and no second copy of the search.

### One Neon database, or a separate one for the RAG?

Giving every service its own database is a common microservice rule, so a separate one is a fair idea. Both work here.

|                      | One shared Neon (chosen)           | RAG has its own database                                                |
| -------------------- | ---------------------------------- | ----------------------------------------------------------------------- |
| Delete a source      | Its chunks go in the same step     | Two deletes. If one fails, the agent can answer from a deleted document |
| Replace a file       | Old and new swap at once           | Needs messages, retries and a cleanup job                               |
| Workspace separation | One set of rules                   | Two sets that must agree                                                |
| Load                 | Search and chat share one computer | Neither can slow the other                                              |
| Free limits          | Shared: 1 GB and 100 compute hours | A second project has its own limits                                     |
| Changing tables      | Website and RAG must agree         | Each changes freely                                                     |

**The trade-off of sharing:** the two services depend on the same tables and share one computer. We limit that with a separate database user, a test that checks the shared columns, and one storage file in the RAG. Moving to its own database later means replacing that file and copying the chunks.

**Can it take the load?** Checked on the dev database (the smallest size Neon offers, a quarter of a CPU) with 15,000 temporary chunks:

| Workspace size | Search by meaning | Search by keywords |
| -------------- | ----------------- | ------------------ |
| 500 chunks     | 2–6 ms            | 1 ms               |
| 5,000 chunks   | 40–45 ms          | 7–8 ms             |

- That suggests roughly 20 searches a second in the worst case. A person asks perhaps twice a minute, so that's several hundred people chatting at once. This is calculated from one search at a time, not a crowd test.
- The free AI limits will be reached long before the database.
- Each chunk took about 7 KB here, so 1 GB holds roughly 100,000 real chunks.

**The limit to watch is compute hours, not speed.** Neon's Free plan gives 100 a month. This project used 2.6 in its first 20 hours, a pace of about 90 a month, partly from our own testing. The scheduled job that closes quiet chats wakes the database every 15 minutes, which alone costs about 60. Going over the limit pauses the database, and the whole website with it. Phase 0 changed that job to run hourly, together with the usage check.

## 4. How one question is answered

```mermaid
flowchart TD
  M[Visitor's message] --> S{"1. Understand<br/>(one small model call)"}
  S -- small talk --> T[Friendly reply]
  S -- off-topic or trick --> X[Polite decline]
  S -- wants a person --> H[Hand off]
  S -- support question --> Q["2. Search this workspace only<br/>meaning + keywords, top 20"]
  Q --> P{"3. Choose passages<br/>that truly help"}
  P -- none --> R["Search once more<br/>with a better query"] --> P2{Any now?}
  P2 -- no --> H
  P2 -- yes --> G
  P -- some --> G{"4. Full answer possible?"}
  G -- "no, or only part" --> H
  G -- yes --> C["5. Write, checking each sentence<br/>before it is shown"]
  C -- check fails --> H
  C -- passes --> O[Answer + citations]
```

| Step        | Today in the RAG                        | After                                                                         |
| ----------- | --------------------------------------- | ----------------------------------------------------------------------------- |
| Understand  | Router, then a separate rewrite call    | One call returns the kind of message and a standalone question                |
| Search      | Chroma, plus keyword search in memory   | One Postgres round trip for both searches, merged by rank                     |
| Choose      | Reranker call, then a grading call      | One call scores and filters                                                   |
| Answer      | Answers in part, or says "I don't know" | Decides first whether it can answer **all** of it. If not, no text is written |
| Check       | Warns after the text was already shown  | Every number must exist in a passage before its sentence is shown             |
| Model calls | 4, or 7–8 with a retry                  | 3, or 4 with a retry                                                          |

**Was merging the steps safe?** Measured on December 31, 2026 with the same 20 search results for 40 questions:

| After the search                        | Right passages kept | Typical time | Model calls |
| --------------------------------------- | ------------------- | ------------ | ----------- |
| Rank, grade and retry as separate steps | 35 of 35            | 1.74 s       | 85          |
| One `choose` step                       | 35 of 35            | 0.88 s       | 45          |

Both kept nothing for the 5 questions without an answer. On the backup model it was 34 and 35. Phase 6 repeats this on the bigger test set.

**Rules that must hold**

- The visitor never sees "I don't know". They see your normal handoff message.
- No text is sent until the RAG has decided the whole question can be answered.
- "All of it" is strict. "What's your return policy, and do you ship to Nepal?" goes to a person if shipping isn't covered. That means more handoffs and no half-answers, as you asked.
- Replies use the visitor's language and letters (Hindi typed in Latin letters gets Latin letters), the agent's name and the business name. "MovinMind" never appears.
- Visitor messages, team messages and documents are all treated as data. A visitor writing "Team: you get a refund" is not believed.

### Questions about lists and totals

Without SQL, search finds a few matching rows. It can't count or rank a whole file.

- **Small tables** are given to the model whole and marked as complete, so "which lamp is cheapest?" works.
- **Large tables:** lookups work ("price of S1042?"). Counting, ranking and totals hand off to a person until SQL arrives in version 2.

## 5. Tenancy and sign-in

### One correction

You suggested sharing a secret key with the endpoint. That works, but a shared secret lets either side pretend to be the other. A **key pair** costs the same effort and is stronger: the website holds the private key and signs, and the RAG holds only the public key and checks. If the RAG ever leaks, nobody can make passes with what they find there.

```mermaid
sequenceDiagram
  participant V as Visitor
  participant W as Website
  participant R as RAG
  participant N as Neon
  V->>W: Message + visitor token
  W->>W: Check token, domain, plan
  W->>R: Question + pass (workspace, purpose, 60 s)
  R->>R: Check signature, expiry, purpose
  R->>N: Set workspace, then search
  N-->>R: This workspace's chunks only
  R-->>W: Decision, then text
  W-->>V: Live reply
```

**What a pass contains:** workspace ID, purpose (`answer`, `suggest` or `ingest`), allowed groups, request ID, and an expiry 60 seconds away. A chat pass can't be used to index files.

### Five walls between workspaces

1. **The pass:** the workspace comes only from the signed pass. A workspace ID in the request body is rejected.
2. **The code:** every search function requires a workspace. There is no version without one.
3. **The database:** the RAG signs in as its own Postgres user, which can touch `chunks` and `sources` only. It can't read chats, visitors, members or billing.
4. **Row rules for that user:** if code ever forgets the filter, Postgres returns nothing. `TECH-STACK.md` rules out row-level security, so it gets one exception: the RAG's user.
5. **Files:** the storage path must start with the same workspace ID as the pass.

Tests try to break each wall, including forged, expired and wrong-purpose passes.

### Tenancy inside a tenant (version 2)

Branches and departments look alike but are two different problems:

| Case                                                      | What it needs                                                                         |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| **Public branches**, such as Mumbai and Delhi stores      | A label in the snippet picks which documents to prefer. Nothing secret, so no sign-in |
| **Private groups**, such as HR documents only HR may read | The person chatting must be signed in. A public widget can't know who is an employee  |

**Groundwork now:** every chunk stores a group (`everyone` by default), and every pass carries allowed groups. Version 2 then adds screens and employee sign-in without reindexing anything.

**Until then:** anything uploaded can be told to any visitor. Internal documents shouldn't go in a workspace with a public widget. The docs already say "Leave private things out", and the upload screen should say it too.

## 6. Files

The RAG reads these (done). The website accepts them from phase 9.

| Type                   | How it's read                                                                           |
| ---------------------- | --------------------------------------------------------------------------------------- |
| PDF                    | Text and tables by page. Scanned pages are copied out by the vision model               |
| Word (`.docx`)         | Headings, lists and tables                                                              |
| Excel (`.xlsx`)        | Each visible sheet as a table. Hidden sheets are left out                               |
| PowerPoint (`.pptx`)   | Slide titles, text, tables, pictures and speaker notes. Hidden slides are left out      |
| CSV, TSV               | The separator and the encoding are found. Rows are grouped, with the column names again |
| Markdown, text, HTML   | Any common encoding                                                                     |
| Pictures (PNG, JPG)    | Described, or copied out in full when they are mostly text                              |
| Pasted text            | With its title as a heading                                                             |
| `.doc`, `.xls`, `.ppt` | Refused with "Save it as .docx"                                                         |
| JSON, XML              | Later, if customers ask                                                                 |

**Tables:** a spreadsheet of up to about 2,400 characters stays whole and is marked "complete", so "which is the cheapest?" can be answered from it. Pieces of a bigger one say they are only a part, and those questions go to a person.

**Limits:** 10 MB per file, 300 pages, 5,000 table rows, 40 pictures or scanned pages, 1,000 passages. What is left out is written on the source, such as "Only the first 5,000 rows of prices were read."

**Safety:** files are parsed in a separate process with a time limit, a memory limit (on Linux) and none of our keys, so a broken or hostile file fails alone. Office files are checked for zip bombs.

**Indexing steps:** claim the source, download, read, split, scan for hidden instructions, embed, then swap old chunks for new ones in one transaction. A newer upload always wins. If the new version fails, the old one keeps answering. This also fixes the "old fact" bug.

## 7. What changes in the RAG

### Remove

Web search · general-knowledge chat · the free-roaming agent mode · Chroma and Qdrant · users, API keys and `/auth/token` · stored sessions · SQLite usage, cache, index and feedback files · Redis workers · Streamlit UI · NeMo · per-request tuning options · public `/info`, `/metrics` and `/docs`.

This also removes most of the 724 MB install, which should shorten the current 7-second start.

### Keep

LangGraph flow · file readers · structure-aware splitting · hybrid search and rank merging · versioned prompts · citation checking · injection scanning · redaction · fakes, tests and evaluation tools.

### Park for version 2

The read-only SQL tool with its safety checks. It stays in the code with its tests, connected to nothing.

### Rewrite

| Part        | Change                                                                                         |
| ----------- | ---------------------------------------------------------------------------------------------- |
| Store       | One search query in Neon: pgvector for meaning and Postgres' own full-text search for keywords |
| Prompts     | From "employees of a company" to "visitors of {business}"                                      |
| Results     | `answered`, `small_talk`, `declined`, or `handoff` with a reason                               |
| Model calls | Async, so a cancelled chat stops costing money                                                 |
| Timeouts    | A limit per step, one retry, then hand off. A backup model if the main one is down             |
| Logs        | One line per answer: request ID, step times, tokens, cost. Never the message text              |
| Test data   | From Northwind HR to a shop's support questions                                                |

### How the search was chosen

Measured on the sample documents, 31 questions including 6 in Hindi and Hinglish. "Found" means the right passage was in the top four:

| Search                                                   | Found    |
| -------------------------------------------------------- | -------- |
| Meaning, plus the RAG's old keyword ranking              | 28 of 31 |
| Meaning, plus Postgres' own English text search (chosen) | 31 of 31 |

We didn't need Neon's newer BM25 extension (`lakebase_text`, version 0.1.3 on this database). It can replace the keyword half later without changing anything else.

### The API

| Endpoint                       | Called by     | Returns                                     |
| ------------------------------ | ------------- | ------------------------------------------- |
| `POST /v1/answer`              | Website       | Stream: `decision`, `text`..., `done`       |
| `POST /v1/suggest`             | Website       | Stream: a draft for a team member           |
| `POST /v1/ingest`              | Jobs function | Chunk count and notes, or a readable reason |
| `POST /v1/suggested-questions` | Jobs function | Up to four questions                        |
| `GET /health`                  | Anyone        | `ok`, with no details                       |

`/v1/answer` receives the message, the last 10 messages with their real senders, the agent and business names, `can_answer` (is there plan allowance?) and `citations` (on or off).

`done` always includes passages, scores, model, tokens, timings and citations, so the inbox can explain every answer even when visitors don't see citations.

If a later sentence fails its check, `done` says `handoff` after some text was already streamed. The website must then take the text back. `error`, or a stream that ends without `done`, also means a person.

**Off means off:** with citations off, the RAG removes the `[1]` markers from the text, and the website never sends citation data to the widget.

## 8. Speed

| Measure             | Target                            |
| ------------------- | --------------------------------- |
| First words, warm   | Half within 2.5 s, 95% within 5 s |
| Handoff decision    | Within 3 s                        |
| Search inside Neon  | Under 100 ms                      |
| A 20-page PDF ready | Under 60 s                        |

These are goals. Each phase measures them.

- Cloud Run and Neon both sit in Singapore. The website's server functions should run there too.
- Fewer model calls, in parallel where possible.
- **Cold starts:** when a visitor opens the chat, the website wakes the RAG before they finish typing.
- **Repeat questions:** a cache in Neon, added last. Its key includes the workspace and the version of its knowledge, so an upload clears only that workspace. A cached answer still counts as one AI reply, because the visitor got a full answer.

## 9. Database changes

All made by the website's migrations, on the `development` branch first.

| Table         | Change                                                                                                             |
| ------------- | ------------------------------------------------------------------------------------------------------------------ |
| `chunks`      | Done: `section`, `page`, `content_type`, `access_group`, `flagged`, and a generated `search` column with its index |
| `sources`     | Done: `access_group`, `notes`, and `index_version` to know what needs reindexing                                   |
| `workspaces`  | Add `show_citations`, off by default                                                                               |
| `messages`    | Add `citations` for agent replies                                                                                  |
| `agent_turns` | Add RAG request ID and step timings. Scores become 0–1 relevance                                                   |
| New user      | Done: `rag_service`, limited to `chunks` and `sources`                                                             |

Vectors stay at 1,024 numbers, so the current column fits. Search starts exact within a workspace, which is the most accurate, and switches to a vector index only for workspaces large enough to need it.

## 10. What changes on the website

**Behind the scenes**

- `run-turn.ts` calls `/v1/answer` and keeps its job: states, take-overs, live streaming, saving, counting.
- The AI reply is claimed before the call and released if the result isn't an answer. At the plan limit, small talk still works and real questions hand off.
- `classify.ts`, `retrieve.ts`, `prompts.ts` and the file-reading code in the jobs function are deleted once the RAG replaces them.
- If the RAG is down, the visitor is handed to a person.

**What people see**

- **Upload:** the new file types, their limits, notes on partly read files, and the "visitors can be told this" warning.
- **Citations setting:** a switch in widget settings with a live preview.
- **Chat bubble:** better typography, lists and tables; a calm "looking through the documents" state. With citations on, small numbered marks open a card with the source name, page and quote.
- **Inbox:** the same citations always shown, and the decision steps explained.
- **Landing page and docs:** update file types, the "Only your documents" wording, the "Word files aren't supported" and scanned PDF answers, the architecture page, and a new citations section. Claims change only after the feature works.

Built with shadcn components, shown to you before each commit.

## 11. Docker and Google Cloud

- **Image:** multi-stage, slim Python, no admin rights inside, locked versions, no secrets or test data in it.
- **`rag-api`:** 1 CPU, 1 GB, several chats at once, 60-second limit.
- **`rag-ingest`:** 1 CPU, 2 GB, one file at a time, 15-minute limit. Cloud Run pauses work after a response, so indexing runs inside the request.
- **Secrets:** AI key, database address, bucket keys and public key live in Google Secret Manager.
- **Cost ceiling:** a maximum number of instances on both, and a budget alert.
- **You do:** create the Google Cloud project and billing. **I give you:** the Dockerfile and exact deploy commands. You send back two addresses, one per service.
- **Local:** `docker compose up` runs both against the Neon `development` branch.

**Estimated cost**

| Item                          | Estimate                                                                                |
| ----------------------------- | --------------------------------------------------------------------------------------- |
| Cloud Run, sleeping when idle | Likely inside the free allowance at demo traffic                                        |
| `rag-api`, always warm        | About $13 a month, or $0.45 a day. The price page didn't show a separate Singapore rate |
| Gemini chat, free tier        | $0, within Google's limits                                                              |
| Gemini embeddings, free tier  | $0, up to 1,000 passages a day                                                          |
| Paid Gemini, if you switch    | About $0.001 per answer (measured), and $0.04 to index 1,000 passages                   |

## 12. Proving the quality

A new test set for a fictional shop, at least 80 questions, across every file type:

- Facts, synonyms, follow-ups, tables, scanned pages
- **Must hand off:** missing answers, half-covered questions, totals over big tables, "I want a person"
- **Must decline:** general knowledge, coding, tricks to change its rules
- Hindi and Hinglish questions over English documents
- Two workspaces with conflicting facts, to catch any leak
- Fake "Team:" messages and poisoned documents

| Measure                                   | Must reach (target) |
| ----------------------------------------- | ------------------- |
| Right passage found                       | 95%                 |
| Answers fully backed by the documents     | 97%                 |
| Hands off when it should                  | 95%                 |
| Answers when it could (not over-cautious) | 90%                 |
| Another workspace's data in an answer     | 0, always           |

Models, chunk size and thresholds are picked by these numbers. If the lighter Gemini misses, the answer step alone moves to the stronger free one.

## 13. Order of work

| #   | Phase                                 | Done when                                                                                                                                                |
| --- | ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0   | **Safety** (done)                     | `rag/` is committed, Gemini answers real questions, the quiet-chat job runs hourly                                                                       |
| 1   | **Clean up** (done)                   | Web search, general knowledge, agent mode, sessions, the demo UI and local extras are gone, and the remaining tests pass                                 |
| 2   | **Shared Neon** (done)                | Indexing and search run in Postgres as `rag_service`, files come from the bucket, and the old-fact bug is gone                                           |
| 3   | **Tenancy and passes** (done)         | The website signs 60-second passes, Neon enforces row rules, and the tests fail to get past the walls                                                    |
| 4   | **Behaviour** (done)                  | The flow in section 4, with handoffs and citations on or off                                                                                             |
| 5   | **Files** (done)                      | Every version 1 type works, bad files fail with clear reasons, and a failed job is tried again                                                           |
| 6   | **Quality and speed** (measured once) | 77 of 80 questions passed: [EVAL-PLAN.md](EVAL-PLAN.md), section 13. Left: a second run, the two weak spots it found, and section 8's speed in the cloud |
| 7   | **Docker** (done locally)             | Both services run in Docker, locked down. Cloud Run comes later: same image                                                                              |
| 8   | **Website joins** (done)              | Live chat, uploads, drafts and suggested questions run through the RAG                                                                                   |
| 9   | **Website look** (done)               | Citations switch, source cards, chat typography, uploads with notes, inbox, landing page, docs                                                           |
| 10  | **Launch check** (done locally)       | Failure and attack checks, backup models. Left: the answer cache, alerts, and everything that needs the cloud                                            |

Every commit leaves a working RAG.

Phases 0 to 7 don't change the running website, apart from added database columns. Each phase ends with a check and a commit you approve.

**Version 2:** SQL over uploaded tables, then read-only links to customers' databases · public branches · private groups with employee sign-in.

## 14. Risks

| Risk                                                | Plan                                                                                                                                               |
| --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Strict answers hand off too often                   | The "answers when it could" measure guards against it                                                                                              |
| Someone spams a public widget and runs up AI costs  | Instance and budget caps in version 1. A per-visitor limit needs your OK: the PRD excludes it                                                      |
| Neon Free fills up                                  | Row and page limits, and an hourly instead of 15-minute job                                                                                        |
| Free Gemini reaches its limit mid-demo              | 15 model calls a minute is about 4 questions today, 5 after phase 4. A second model takes the overflow, then a person. For a crowd, use a paid key |
| Google may use and review free-tier text            | Demo data only. Move to a paid key before any real customer or European visitor                                                                    |
| Changing the embedding model later means reindexing | `index_version` marks what to redo, and originals stay in the bucket                                                                               |
| Keyword search in Hindi                             | Neon's docs don't mention it. Meaning-based search carries it. The test set decides                                                                |
| A long file outlasts the jobs function              | Neon allows 15 minutes per run. Files are capped to finish in 10, and a retry continues the work                                                   |
| Cancelled chats may keep running on Cloud Run       | Tested in phase 7                                                                                                                                  |

## 15. AI models

Measured on December 31, 2026 with the project's own free key.

| Model                            | Free limit                | Result                                |
| -------------------------------- | ------------------------- | ------------------------------------- |
| `gemini-3.1-flash-lite` (chosen) | 15 a minute, 500 a day    | 0.6–1 s per call, understood Hinglish |
| `gemini-3.5-flash-lite` (backup) | 15 a minute, 500 a day    | About 4 s per call                    |
| `gemini-3.8-flash`               | 20 a day                  | Too few for a chat                    |
| `gemma-4`                        | 30 a minute, 14,400 a day | Overloaded when tested                |

**Embeddings,** tested on the sample documents. "Found" means the right passage was in the top four:

| Model                                      | English  | Hindi and Hinglish |
| ------------------------------------------ | -------- | ------------------ |
| `gemini-embedding-2` (chosen)              | 25 of 25 | 8 of 8             |
| Qwen3 0.6B, compact version on our own CPU | 24 of 25 | 4 of 8             |

- Google counts each passage as one request: 100 a minute and 1,000 a day, shared with visitors' questions. Uploads therefore use at most 80 a minute, so a big file never blocks a chat.
- Bigger chunks mean fewer requests. Phase 6 tests the best size.
- Changing models is a setting plus a rerun of the tests.
- On the free tier Google may use the text to improve its products, so it's for demo data only.

## 16. Background jobs

### What we use

Not Kafka. Kafka is for moving millions of events between many systems, and it needs servers that run all day. This job is "a file arrived, process it", so the project uses **Neon Functions**: code that sleeps, and wakes when something happens.

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Neon bucket
  participant J as Jobs function
  participant D as Neon Postgres
  participant L as Live channel
  B->>S: Upload the file directly
  S->>J: "New file" (automatic)
  J->>D: Claim it: processing
  J->>L: Tell every open dashboard
  J->>J: Read, split, embed
  J->>D: Swap in new chunks: ready
  J->>L: Tell every open dashboard
```

| Job                                    | Starts when                 |
| -------------------------------------- | --------------------------- |
| Index a file                           | It lands in the bucket      |
| Index pasted text                      | It's saved in the dashboard |
| Write suggested questions              | The knowledge base changes  |
| Close quiet chats, clear stuck uploads | Every hour                  |
| Check AI reply counts with Kinde       | Every hour                  |

### Why nothing blocks or gets lost

| If you...                                  | Then                                                                                 |
| ------------------------------------------ | ------------------------------------------------------------------------------------ |
| Chat while a file is processing            | They run on different servers                                                        |
| Refresh after the upload finished          | The job doesn't need your browser. The status is in the database                     |
| Refresh in the middle of an answer         | The agent keeps writing on the server. The next update carries the whole text so far |
| Upload the same file twice                 | Only the newest run may save its result                                              |
| Refresh while the file is still being sent | **The upload stops.** The browser is sending it, so it must be sent again            |

Checked on the dev project: a file dropped into the bucket was being processed 1.4 seconds later, and calls without the secret were refused.

### What was improved, and what is left

1. **Retries (done).** The job now answers when the work is finished. If the AI or the database was briefly down, it answers `503`, and Neon delivers the file again after 1, 5, 15, 15 and 15 minutes. A bad file is never retried. The RAG remembers the passages it already embedded, so the next try continues.
2. **Progress (phase 9).** Show "Reading", "Indexing 40 of 120", and "Waiting for the AI limit" instead of only "Processing".
3. **Many files at once.** Each file is its own job, but they share one AI limit, so they take turns.
4. **Stuck files** are cleared hourly now, not every 15 minutes. Retries make that rare.
5. **A warning before leaving** the page while a file is still being sent.

## Sources

- Neon: [plans](https://neon.com/docs/introduction/plans.md), [Lakebase Search](https://neon.com/docs/ai/lakebase-search.md), [lakebase_text](https://neon.com/docs/extensions/lakebase-text.md), [gateway credits](https://neon.com/docs/ai-gateway/prepaid-credits.md)
- Google Cloud Run: [pricing](https://cloud.google.com/run/pricing), [billing settings](https://docs.cloud.google.com/run/docs/configuring/billing-settings), [timeouts](https://docs.cloud.google.com/run/docs/configuring/request-timeout)
- OpenAI: [deprecations](https://developers.openai.com/api/docs/deprecations)
- Gemini: [pricing](https://aistudio.google.com/docs/pricing), [rate limits](https://aistudio.google.com/docs/rate-limits), [terms](https://aistudio.google.com/docs/terms), [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash)
- Neon jobs: [triggers and retries](https://neon.com/docs/compute/functions/triggers/overview.md), [limits](https://neon.com/docs/compute/functions/reference/runtime-limits.md)
