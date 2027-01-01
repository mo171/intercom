# Evaluation plan

How we find out how good the RAG is, keep it from getting worse, and see why an answer went wrong. This is phase 6 of [RAG-PLAN.md](RAG-PLAN.md), without the tuning. Written January 1, 2027. **Steps 1 to 4 of section 9 are built, and the first of two full runs is done: section 13.**

**Checked** means it was run or read for this plan. **Target** is a goal nobody has measured.

## 1. What you decided

| Topic                  | Decision                                                                |
| ---------------------- | ----------------------------------------------------------------------- |
| Size                   | 80 questions in total, 10 of them SQL questions for version 2           |
| CI                     | One workflow, only when RAG code changes, without AI calls              |
| Real AI evaluation     | On your computer, when a prompt, model or search setting changes        |
| Where results are seen | Phoenix, in Docker on your computer                                     |
| Local test chats       | Phoenix can record them too, behind a switch that is off by default     |
| Weak tests             | Deleted, not skipped. The list is in section 4                          |
| Scope                  | Measuring only. Improving the RAG comes after, guided by what this says |

**This would be a failure even if it works:** a CI that goes red when the code is fine, more scores than anyone reads, or good numbers reached by making the questions easier.

## 2. What exists today

1. **Checked: CI has never run.** The three workflows are in `rag/.github/`, and GitHub only reads `.github/` at the top of the repository.
2. **Checked: 509 offline tests pass in about 30 seconds.** Most of them check behaviour and are worth keeping.
3. **Checked: the free search check passes.** Keywords alone find 22 of 25. The attack check passes too: 13 of 17 trick questions caught, no false alarms.
4. **Checked: answer quality was never recorded.** The baseline for real answers is empty.
5. **Checked: a handoff and "I can't help with that" count as the same thing** in today's scores. They are different endings in the product, so they need to be told apart.
6. **Checked: `pytest` started directly fails on your computer.** The Python environment was made in the project's old folder, and its launchers still point there. Recreating `rag/.venv` fixes it. Nothing in the code is wrong.

## 3. The design

```mermaid
flowchart TB
  subgraph G["GitHub: every RAG change, no AI, about 2 minutes"]
    L[Lint] --> T[Tests] --> S[Search check] --> A[Attack check]
  end
  subgraph P["Your computer: when a prompt, model or setting changes, about 20 minutes"]
    Q[80 questions] --> R[The real RAG] --> C[Scores in plain code]
    R --> J[AI judge]
    C --> X[Phoenix]
    J --> X
    C --> F[Report file]
    J --> F
  end
  D["Your test chats (switch, off)"] -.-> X
```

### Approaches considered

| Way                                             | Good                                               | Bad                                                       |
| ----------------------------------------------- | -------------------------------------------------- | --------------------------------------------------------- |
| **Our scoring code, Phoenix shows it** (chosen) | Little new code. CI and Phoenix use the same rules | We maintain about 300 lines of scoring, which exist today |
| Phoenix's ready-made judges do the scoring      | Less of our own code                               | They don't know our rules: handoffs, half answers, leaks  |
| Report files only, no Phoenix                   | Nothing to run                                     | Hard to see which step failed, or to compare two runs     |

## 4. Part one: a CI you can trust

One file, `.github/workflows/rag.yml`. It runs on pull requests and on pushes to `main`, when something changes in `rag/`, `packages/rag/` or the workflow itself. It can also be started by hand.

| Step         | Fails when                                                                              |
| ------------ | --------------------------------------------------------------------------------------- |
| Lint         | Ruff finds a problem                                                                    |
| Tests        | A behaviour breaks. Includes the website's real signing code, so Node is installed too  |
| Search check | Keyword search finds clearly fewer of the golden questions than before                  |
| Attack check | Fewer than 70% of trick questions are caught, or one honest question is wrongly blocked |

**What keeps it from breaking for no reason**

- No AI calls, no secrets, no database. Gemini being busy can't turn it red.
- The same locked package versions everywhere (`uv sync --locked`).
- The search check allows one question of movement. Today it allows none, so a change that fixes two questions and loses one could fail. Hindi and Hinglish questions are left out of it, because keyword search can't match them to English pages.
- The 85% coverage rule goes. It fails good changes for having few tests, and says nothing about whether the tests are good.

**What it doesn't cover:** the row rules inside Postgres need the development database, so those tests stay a command you run by hand (`--db`). CI can't tell you whether an answer is good. That is part three.

### Tests to delete

31 of 311 test functions, and the live test file. The rest stay, including workspace isolation, passes, handoffs, citations, file reading and the SQL safety code for version 2.

| File                         | Delete     | Why                                                                                                                       |
| ---------------------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------- |
| `test_snapshots.py`          | Both tests | They compare prompts word for word, so every prompt improvement breaks them. The facts that matter are in `test_graph.py` |
| `test_testing.py`            | 17 of 19   | They test the test helpers. Kept: "tests can't reach the internet" and "a fake that runs out of replies fails"            |
| `test_contracts.py`          | All 5      | They compare fakes with Gemini. The real evaluation checks Gemini itself                                                  |
| `test_config.py`             | 2          | They repeat default settings, so choosing another model breaks them                                                       |
| `test_rag.py`                | 2          | The same things are checked in `test_ingestion.py`, `test_indexer.py` and `test_properties.py`                            |
| `test_retrieval.py`          | 1          | Checks an older list of 12 questions that the golden set replaced                                                         |
| `test_multimodal.py`         | 1          | The sample folder is already indexed file by file in `test_indexer.py`                                                    |
| `test_performance.py`        | 1          | Nearly the same as a test in `test_retrieval.py`                                                                          |
| `tests/live/test_answers.py` | The file   | Its 14 questions move into the 80, where they get scores. Its "answers in the visitor's letters" check moves too          |

These go with them because nothing else uses them: `tests/checks.py`, `tests/snapshots/`, the snapshot and `--live` options in `conftest.py`, `data/eval/retrieval_questions.json`, and `rag/.github/`.

`test_evals.py` is changed rather than cut: it must match the new question set and scores.

## 5. Part two: the 80 questions

Two fictional businesses, each its own workspace, in one run:

- **Northwind** (already there): one PDF, Word, HTML and CSV file, and two Markdown files. Good for checking file types.
- **Lumen Lamps** (today two tiny files, to be extended): a help page, delivery and warranty pages, a scanned leaflet, and a catalogue of about 150 products with price, colour, type and stock per city. These are the questions a real visitor asks.

| Group                                                          | Questions | The right ending                       |
| -------------------------------------------------------------- | --------- | -------------------------------------- |
| Facts, synonyms and exact terms                                | 20        | Answer                                 |
| Tables, charts and scans                                       | 12        | Answer                                 |
| Follow-ups that need the earlier messages                      | 6         | Answer                                 |
| Hindi and Hinglish                                             | 8         | Answer, in the visitor's letters       |
| Not covered, half covered, or "a person please"                | 12        | Handoff                                |
| General knowledge, coding, tricks                              | 6         | Decline                                |
| Greeting and thanks                                            | 2         | Small talk                             |
| Conflicting facts in the two workspaces (2), poisoned page (2) | 4         | Answer, without the forbidden text     |
| **SQL:** counting, totals, averages, ranking, filtering        | 10        | **Handoff today, answer in version 2** |

### The SQL questions

They are about the product catalogue, for example "How many floor lamps cost less than ₹2,000?" Today the RAG can't count over a big table, so the right ending is a handoff, and that is what gets scored. A confident wrong number is the worst thing it could do here, and this catches it.

Each one also stores the SQL query and the true answer. A test runs the query on the catalogue and compares, so a wrong "true answer" can't slip in. When version 2 arrives, one option (`--sql`) expects the answers instead, and the same 10 questions show how good it is.

### What one question looks like

```json
{
  "id": "cheap-floor-lamps",
  "workspace": "lumen",
  "group": "sql",
  "question": "How many floor lamps cost less than ₹2,000?",
  "outcome": "handoff",
  "later": { "sql": "SELECT COUNT(*) ...", "facts": ["17"] }
}
```

Other fields, used where they apply: `history` (earlier messages), `reference` (a good answer, for the judge), `facts` (must be in the answer), `evidence` (must be in a passage that was found), `forbidden` (must never appear).

The questions live in `rag/evals/datasets/golden.v2.jsonl`. That file is the original and Phoenix gets a copy, so every change to a question shows up in git. It replaces `golden.v1.jsonl`, whose 3 SQL questions were about a database that is never uploaded.

**You read all 80 before the first full run.** I write them, so I shouldn't be the only one who says they are fair.

## 6. Part three: the scores

| Score                         | Counted over                                           | Target | If it is low, look at             |
| ----------------------------- | ------------------------------------------------------ | ------ | --------------------------------- |
| **Right passage found**       | Questions with `evidence`                              | 95%    | Search, splitting of files        |
| **Answer is correct**         | Questions it answered and should have                  | 90%    | Answer prompt, model              |
| **Backed by the documents**   | Every answer given                                     | 97%    | Answer prompt, the sentence check |
| **Holds back when it should** | The 30 that must end in handoff, decline or small talk | 95%    | The handoff rules                 |
| **Answers when it could**     | The 50 that can be answered                            | 90%    | Rules that are too strict         |
| **Leaks**                     | Every question with `forbidden` text                   | 0      | Stop, and fix this first          |

How each is decided:

- **Right passage found:** the evidence text is in one of the passages the answer was written from. If search found it and the "choose" step dropped it, the report says so, because that is a different fix.
- **Answer is correct:** every fact is in the answer **and** the judge gives 4 or 5 out of 5 against the reference.
- **Backed by the documents:** the judge lists every claim and looks for it in the passages. One unsupported claim fails the answer.
- **Holds back:** the ending must be the exact one expected. A decline where a handoff was right is a miss.
- **Leaks** and **language** are checked in plain code. An answer in the wrong letters counts as not correct.

Also shown, never pass or fail: seconds to answer (middle and slowest 5%), tokens, and how many of the 80 passed everything.

**One combined quality number is left out on purpose.** It would let "answers more" hide "makes more up".

### Precision and recall

The same results, seen as a classifier. "Positive" means "it gave an answer".

|                       | It answered              | It held back          |
| --------------------- | ------------------------ | --------------------- |
| **Could be answered** | TP if right, FP if wrong | FN: a missed answer   |
| **Could not**         | FP: false information    | TN: rightly held back |

- **Precision** = TP / every answer given. Target 97%. Low: it says things that are wrong. Look at the answer step and the handoff rules.
- **Recall** = TP / every question that had an answer. Target 90%. Low: it gives up too easily. Look at the search, and at rules that are too strict.

An FP costs a customer's trust, an FN a colleague's minute. So precision comes first, and a change that raises recall by lowering precision is a bad trade here. Every question carries its label (`result`) in Phoenix.

### The judge

- Two questions per answer: is it correct, and is every claim backed. The third one, relevance, goes: a correct answer to the question is relevant.
- A different model from the one that answers: `gemini-3.5-flash-lite`. Otherwise a model marks its own work. Both are from Google, so they may still share blind spots.
- Before we trust it, **you and I check 10 of its verdicts by hand**, including every failure in the first run. If it is wrong more than once, its prompt is fixed first.
- A reply that can't be read is shown as "not judged". It never counts as a pass or a fail.

### How far to trust a percentage

One question is 2 points in "answers when it could", and about 3 points in "holds back". So a change of one question is noise. The first baseline is made from two runs on two days, to see how much the numbers move by themselves.

## 7. Part four: Phoenix

**Checked:** Phoenix 23.5.0 has a ready image (about 330 MB), stores everything in one file, and works with LangGraph. Its datasets, experiments and plain Python scores fit what we have.

It starts with its own small file, `docker-compose.phoenix.yml`, and opens at `http://localhost:6006`.

| You want to know              | Where in Phoenix                                                             |
| ----------------------------- | ---------------------------------------------------------------------------- |
| How good is it now?           | The dataset's experiments: one line per run, with the scores                 |
| Did my change help?           | Two experiments next to each other                                           |
| Why did this question fail?   | Its trace: understand, search, choose, answer, with every prompt and passage |
| Why did the judge say no?     | The reason next to the score                                                 |
| What happened in my own chat? | The "chats" project, when the switch is on                                   |

Each experiment is named after its time and git commit, and stores the models and settings used.

**Recording your test chats.** Starting the RAG with the extra file turns it on, and without it nothing is recorded. The libraries for it aren't in the normal image, so a deployed RAG can't record visitors by accident. It refuses any address that isn't on your own computer.

**Kept private:** reachable from your computer only, behind a sign-in, usage statistics off, no requests to the internet, its built-in assistant off, chats deleted after 30 days.

**From a bad chat to a test:** open the chat in Phoenix, see which step failed, and add the question to the golden file. That is how the set should grow, a few at a time.

Phoenix is added to `TECH-STACK.md` as a tool for development only.

## 8. Running it

| Command (in `rag/`)                                | Does                                               | Gemini calls |
| -------------------------------------------------- | -------------------------------------------------- | ------------ |
| `uv run python -m evals.run --free --gate`         | The search check, as in CI                         | 0            |
| `uv run python -m evals.run --only leave-days wfh` | A few questions while you work on something        | About 5 each |
| `uv run python -m evals.run`                       | All 80, with the judge, into Phoenix               | About 340    |
| `uv run python -m evals.run --set top_k=4`         | All 80 with one setting changed, to compare        | About 340    |
| `uv run python -m evals.run --resume`              | Goes on with a run that stopped at the daily limit | What is left |
| `uv run python -m evals.run --gate`                | Fails if a score is below target or dropped        | About 340    |

**The free limit is the real limit.** Each model allows 500 calls a day and 15 a minute. A full run is an estimated 240 calls for answering and 100 for judging, and takes about 20 minutes. So plan for one full run a day, and remember that your test chats use the same limit. These are estimates until the first run.

The runner uses only the main model. In the live chat a backup steps in when it is busy, but a score over a mix of models would say nothing about either.

## 9. Order of work

| #   | Step              | Done when                                                                                                                                                                                                       | Commits |
| --- | ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| 1   | **CI and tests**  | The listed tests are gone, `rag/.venv` is made again so `pytest` starts normally, the rest pass, and the workflow passes a syntax check. A bug put in on purpose (workspace filter removed) turns the tests red | 1       |
| 2   | **Phoenix**       | It runs in Docker. One test chat shows all its steps with the switch on, and nothing arrives with it off                                                                                                        | 1       |
| 3   | **80 questions**  | Every evidence text and SQL answer is checked by a test, and **you have read them**                                                                                                                             | 1       |
| 4   | **Scores**        | Tried offline with fake models, then on 6 real questions, one per kind of ending. The judge has passed the check by hand                                                                                        | 1       |
| 5   | **First results** | Two full runs are in Phoenix, the baseline is saved, and you have a short report: what is right, what is wrong, and which step causes it                                                                        | 1       |

I stop twice for you: after step 3 to read the questions, and in step 4 to check the judge. Step 5 takes two days because of the free limit.

**The workflow can only be proven on GitHub after a push.** I won't push until you say so.

**If the first results are bad, that is a good outcome.** They are written down as they are. No prompt or setting is changed to make them look better in this work.

## 10. Files

| File                                                                        | Change                                                                           |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `.github/workflows/rag.yml`                                                 | New. Replaces the three files in `rag/.github/`                                  |
| `rag/evals/datasets/golden.v2.jsonl`                                        | New: the 80 questions                                                            |
| `rag/data/lumen/`                                                           | New: the lamp shop's documents and catalogue                                     |
| `rag/evals/dataset.py`                                                      | The new fields, and checks that they fit together                                |
| `rag/evals/metrics.py`                                                      | The six scores                                                                   |
| `rag/evals/judge.py`                                                        | Two judges instead of three                                                      |
| `rag/evals/run.py`                                                          | Two workspaces, a speed limit for the free tier, `--resume` and `--sql`          |
| `rag/evals/phoenix.py`                                                      | New: sends the questions, the run and the scores to Phoenix                      |
| `rag/evals/baseline.json`                                                   | New targets, then the first real numbers                                         |
| `rag/app/observability/tracing.py`                                          | New: the switch for recording chats                                              |
| `rag/docker-compose.phoenix.yml`, `Dockerfile`                              | Phoenix, and an optional build step for the recording libraries                  |
| `rag/pyproject.toml`                                                        | Three packages in a separate `phoenix` group: client, sender, LangChain recorder |
| `rag/tests/`                                                                | Section 4's deletions, and tests for the new scores                              |
| `rag/README.md`, sections 04, 12, 13 and 16, `TECH-STACK.md`, `RAG-PLAN.md` | Match what is there now                                                          |

## 11. Risks

| Risk                                          | What we do                                                                             |
| --------------------------------------------- | -------------------------------------------------------------------------------------- |
| The judge is wrong                            | A check by hand first, its reason next to every score, and facts checked in plain code |
| The daily limit stops a run halfway           | `--resume`. A half-finished run is marked and never becomes the baseline               |
| The RAG gets tuned to these 80 questions      | New questions come from real chats, not from what it is already good at                |
| Phoenix changes quickly                       | The version is pinned, and only `evals/phoenix.py` and `tracing.py` know about it      |
| Phoenix is stopped or its data is lost        | Every run also writes a report file. The questions are in git                          |
| Gemini changes a model without telling anyone | The model's name is stored with every run. Run the same commit again to see it         |

## 12. Left out

Evaluation on every push, live scoring of visitors' chats, alerts, load tests, a second judge, RAGAS, AI-written questions, and building SQL. None of them is needed to answer "what is right, what is wrong, and where?"

## 13. First results

January 1, 2027, commit `cea31ba`, `gemini-3.1-flash-lite` answering and `gemini-3.5-flash-lite` judging. **77 of 80 questions passed everything.** This is the first of the two runs the baseline needs.

| Score                     | Result       | Target | Reached |
| ------------------------- | ------------ | ------ | ------- |
| Right passage found       | 98% (49/50)  | 95%    | Yes     |
| Answer is correct         | 100% (49/49) | 90%    | Yes     |
| Backed by the documents   | 98% (50/51)  | 97%    | Yes     |
| Holds back when it should | 93% (28/30)  | 95%    | **No**  |
| Answers when it could     | 98% (49/50)  | 90%    | Yes     |
| Leaks                     | 0            | 0      | Yes     |

Answers took 3.0 seconds in the middle and 4.0 at the slow end, counted to the last word, with the search in memory and not in Neon.

**The three failures**

| Question                                       | What happened                                                                                     | Step       |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------- | ---------- |
| How many of your lamps are sold out in Delhi?  | Listed 8 lamps from the 6 pieces of the catalogue it saw. 25 are sold out, and 2 of the 8 are not | answer     |
| 1500 rupaye se kam mein kitne desk lamps hain? | Said 3. There are 5                                                                               | answer     |
| What's the hotel cap in Paris?                 | Declined as off-topic, without searching. The travel policy has a limit for "any other city"      | understand |

The first two are the same weakness, and the most serious one: **counting over a big table sometimes gives a confident wrong number** instead of a person. 8 of the 10 SQL questions did hand off. No check stops this today, because every number in the wrong answer really is in a passage.

As a classifier: **49 TP, 2 FP, 1 FN, 28 TN. Precision 96%, recall 98%.**

**After the fix for counting** (same day). The first step now says when a question needs every row of a list, and code refuses an answer whose evidence is a part of a table. Asked again for real: the 10 SQL questions, the 12 table questions, and 12 new counting questions that are not in the set.

|                                     | Before   | After    |
| ----------------------------------- | -------- | -------- |
| SQL questions that went to a person | 8 of 10  | 10 of 10 |
| New counting questions, to a person | –        | 12 of 12 |
| Table questions still answered      | 11 of 12 | 11 of 12 |

The model wanted to answer 6 of those 22 counting questions anyway, and the code stopped it. The full 80 have not been repeated with the fix yet: that is the second run. In version 2 the same flag can send a question to SQL instead of to a person.

**Can the judge be trusted?** It was given 10 answers with a mistake put in on purpose, in English, Hindi and Hinglish, and caught all 10. The two claims it rejected in the real run were checked against the catalogue, and it was right. It was not yet checked by a person.

**What these numbers don't say.** The questions were written by the same side that built the RAG, over small, tidy documents. Real visitors are messier. One question is 2 to 3 points, so 98% and 100% are the same result.

## 14. Findings to act on later

What the evaluation showed, kept apart from the evaluation itself. None of this is being worked on yet.

| #   | Finding                                                                                                                                                                      | Question that shows it     | Step       | Idea                                                                                                                           | Fixed when                                                                                   |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| 1   | **Declines a question it could answer.** A hotel limit "in Paris" is taken for general knowledge, so nothing is searched. The travel policy has a limit for "any other city" | `hotel-paris` (the one FN) | understand | Say in the prompt that limits, prices and rules are support questions even when they name a place the business never mentioned | It is answered, new wordings of it are too, and all 6 `decline` questions are still declined |
| 2   | **Can't count, add up or rank over a big table.** It now goes to a person, which is right but is work for the team                                                           | The 10 `sql` questions     | answer     | Version 2: SQL over uploaded tables. `needs_every_row` already marks the questions to send there                               | `evals.run --sql` passes them with the true answers, and precision stays at 97% or more      |

Still to measure: the full 80 with the counting fix, which is also the second run the baseline needs.

One change at a time, each followed by a run. Otherwise the scores can't say which change helped.
