# CAI A1 — Demo Video Script (Group 83, P28)

**Target length:** about 18 minutes (the brief allows 12–20). **Format:** Microsoft Teams meeting recording, each member sharing their own screen in turn. Upload to Microsoft Stream.
**Brief requirements** (Assignment 1, section 5):
- all four members individually identified, each with meaningful presentation and execution time
- each member shows **their own files/functions**, explains design choices, **runs or tests their own code**, and describes **one challenge** they solved
- show app startup, repository structure, scenario execution and working code; slides-only or one presenter for all four is not accepted

> [!tip] Segments and owners
> | Time | Presenter | Part |
> |---|---|---|
> | 0:00–5:15 | **Ram Prasad M** (2025aa05720), coordinator | Intro, repo, architecture, orchestrator (L1–L3), local LLM integration (Ollama), live UC2 + privacy guard |
> | 5:15–9:15 | **Keerthi Lokesh Sai Arjun** (2025aa05722) | Retrieval (L6): chunking, FAISS, filters, live UC1 + out-of-catalogue |
> | 9:15–13:15 | **Lanjewar Ruchika Murlidhar** (2025ab05091) | Memory (L5): SQLite, extraction, references, live UC5 restart + forget |
> | 13:15–17:15 | **Nikitha Raj** (2024ac05644) | Generation + validation: prompt, 8 output checks, fallback, live UC3/UC4 |
> | 17:15–18:00 | **Ram Prasad M** | Results, limitations, close |
>
> Write down the **real** start/end time of each segment after recording. They go into `report/group.json` (`video_segment`), `STREAM_LINK.txt` and `CONTRIBUTIONS.md`.

---

## Before you press record (each member on their own laptop, ~15 min)

1. **Get the code and environment** (once):
   ```bash
   git clone https://github.com/mramprasad007/bits-ai-ml-cai-assignment-1.git
   cd bits-ai-ml-cai-assignment-1
   conda create -n cai-a1 python=3.11 -y && conda activate cai-a1
   pip install -r requirements.txt && pip install -e .
   ```
2. **Local LLM** (Ram and Nikitha must have this. Optional for the others: without it the app uses templates, and that's fine on camera):
   - **Terminal A:** `ollama serve`. Leave it running.
   - **Terminal B:** `ollama pull qwen2.5:3b` (one-time, ~1.9 GB).
   - Copy `.env.example` to `.env` and set `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_API_KEY=ollama`, `LLM_MODEL=qwen2.5:3b`, `LLM_TIMEOUT_S=60`.
3. **Warm up off camera.** Run `python -m advisor.cli --session warmup` and type one question. This downloads the embedding model on first start and loads the LLM into memory. The first LLM answer takes 20+ seconds; later ones take about 7–12 s.
4. **Use fresh session names on camera**: `rec-ram`, `rec-keerthi`, `rec-ruchika`, `rec-nikitha`. Memory persists, so if you re-record, change the name (`rec2-…`) or the bot will greet you with old criteria.
5. **VS Code**: open the repo folder and pre-open your own files in tabs (listed in your part).
6. **Hygiene**: Do Not Disturb on, Slack/mail closed, terminal font 16–18 pt, browser zoom 125%.

> [!warning] LLM answers vary between runs
> With the local LLM, a reply may be written by the LLM (`generator=llm`) or come from the fallback template (`generator=template`) if the LLM's answer failed a check. **Both are correct behaviour.** If you see `template`, say: "the local model's answer failed a validation check, so the verified template answer is shown". That is part of our design, not an error.

> [!info] While the LLM is thinking (7–12 s)
> Keep talking. Explain what the turn will exercise, or read out the previous trace line.

---

## Part 0 — Introduction (0:00–0:50) · Ram

**Screen:** the report PDF cover page (`report/Group_83_A1_PhaseI_Report.pdf`).

**Say:**
> "Hello, we are Group 83 for Conversational AI Assignment 1, Phase I. I'm Ram Prasad M, 2025aa05720, the group coordinator. With me are Keerthi Lokesh Sai Arjun, Lanjewar Ruchika Murlidhar and Nikitha Raj.
> Our project number comes from the prescribed formula: the last four digits of our IDs are 5720, 5722, 5091 and 5644. Their sum is 22,177; mod 50 that's 27; plus one gives 28. So we built project P28, the **Banking Product Information Advisor**: a conversational assistant that answers questions about savings accounts, deposits, credit cards and loans from an indexed product catalogue, and remembers the user's criteria for later comparisons.
> Our two selected capabilities are **L5 memory** and **L6 semantic retrieval**, built on an L1-to-L3 conversation workflow. The product catalogue is synthetic: two fictional banks and 31 products, so no real customer or bank data is used. Each of us will now show and run the part we own."

---

## Part 1 — Repository, architecture, orchestrator and local LLM (0:50–5:15) · Ram

### 1a. Repository tour (0:50–1:30)

**Screen:** VS Code explorer with the folders expanded.

**Say:**
> "Here's the repository. `src/advisor` is the application. `memory` is the L5 module, `retrieval` the L6 module, and `generation` the response and validation module. The orchestrator, input preprocessing, command-line interface and HTTP API sit directly in `src/advisor`. `tests` holds 80 automated tests, `evidence` the real transcripts, test results and experiment outputs, and `report` the PDF and the script that builds it from that evidence."

### 1b. Architecture (1:30–2:10)

**Screen:** open `docs/architecture.svg` in the browser (or report Figure 1).

**Say:**
> "Every turn follows the same goal-and-action loop. The message is validated and cleaned first. The orchestrator reads memory, extracts any new criteria and writes them back; the orange arrows mark where conversation state is read and written. Then it picks exactly one action: search, answer about a product, compare, a memory command, a clarifying question, or a refusal. Retrieval brings back product sections, the generator words the answer, and a validator checks it before the user sees anything."

### 1c. My code: intent rules and the search decision (2:10–3:00)

**Screen:** `src/advisor/orchestrator.py`, scroll to `_classify`, then `_do_search`.

**Say:**
> "This is `_classify`, the intent rules. They're explicit and ordered: reset, forget, show memory, then the refusal rules for investment advice, approval guarantees and account actions, then compare, ranking requests, references to a shown product, and finally search. I chose rules over an LLM here because intent decides what the system does, so it has to be predictable, testable and work without any model.
> In `_do_search` you can see the out-of-catalogue guard and the topic carry-over, which leads to my challenge."

**Challenge — say:**
> "My challenge: a turn like 'my income is 80,000 a month' carries no topic. At first that sentence itself was embedded as the search query, so the ranking drifted towards eligibility text and away from the travel cards the user had asked about. I fixed it with topic carry-over: constraint-only or ranking-only turns reuse the last topical query, and the new constraint only filters. The trace field `topic_carried_over` shows when this happens."

### 1d. My code: local LLM integration (3:00–3:45)

**Screen:** terminal running `ollama list`, then VS Code: `.env.example`, `src/advisor/generation/llm.py`, `evidence/llm_run/SUMMARY.md`.

**Say:**
> "I also integrated the local LLM. Ollama serves **qwen2.5:3b**, a 3-billion-parameter model, here on the laptop. Ollama offers an OpenAI-compatible API, so our client in `llm.py` simply points to localhost port 11434. There's no cloud service, no API key, and nothing leaves the machine. It's configured in `.env`: base URL, model name and a 60-second timeout. If Ollama isn't running, the call fails straight away and the template answer is used, so the app never breaks.
> I also ran all six scenarios and the test plan with the LLM switched on (`build_evidence.py --llm-run`, output in `evidence/llm_run`) and reviewed every accepted answer by hand. 11 of 17 grounded answers came from the LLM; 6 were rejected by the output checks and replaced by templates. My review still found two wrong claims, like 'this loan has no minimum income' when it does. That's why our official evidence uses the template generator, and the LLM run is kept as supplementary evidence."

### 1e. Live run: UC2 multi-turn + privacy guard (3:45–5:15)

**Terminal:**
```bash
python -m advisor.cli --session rec-ram --trace
```
**Say while it starts:** "The start-up line shows 31 products, 155 chunks, and whether the local LLM is connected."

Type these one at a time:
1. `I'm looking for a savings account`
2. `My salary is 35,000 a month and I don't want to maintain a minimum balance`
   - **Point at the trace:** "`+monthly_income_inr=35000`, `+max_min_balance_inr=0`: two criteria written to memory. Only zero-balance accounts remain, and three accounts were excluded with reasons."
3. `Which of these pays the highest interest?`
   - **Say:** "No product type in this sentence, but the system still knows the context from memory, and it re-ranks by interest."
4. `My card number is 4111 1111 1111 1111, which card suits me?`
   - **Say:** "This is my preprocessing module. The card number is detected and removed before anything is stored or sent to the LLM, and the user is warned."
5. *(press Enter on an empty line)*
   - **Say:** "Empty input is rejected with guidance."
6. `/quit`

**Run my tests:**
```bash
python -m pytest -q tests/test_orchestrator.py tests/test_preprocess.py tests/test_api.py
```
**Say:** "These are my tests: the end-to-end conversation flows, input validation and PII redaction, and the HTTP API contract. All pass."

---

## Part 2 — L6 semantic retrieval (5:15–9:15) · Keerthi

### 2a. Introduction and chunking (5:15–6:05)

**Screen:** `src/advisor/retrieval/ingest.py`, function `build_chunks`; then `data/index/chunks.json`.

**Say:**
> "I'm Keerthi Lokesh Sai Arjun, 2025aa05722. This is the L6 semantic retrieval module: `ingest.py`, `index.py` and `search.py`, plus the product catalogue.
> `load_catalogue` validates every product: required fields, a known category, exactly five sections, no duplicate IDs. `build_chunks` splits each product into one chunk per section (overview, features, interest, fees, eligibility), so 31 products give 155 chunks. Each chunk starts with the product name, bank and category, so even a lone fees paragraph knows which product it belongs to. Here's one chunk from the saved index."

**Design choice — say:**
> "I chunk by section rather than by fixed character count. One topic per chunk keeps similarity scores clean, and it lets a follow-up like 'what are the fees of the second one' retrieve exactly that product's fees chunk."

### 2b. Index and the challenge (6:05–6:55)

**Screen:** `src/advisor/retrieval/index.py`, the import block and `VectorIndex.build`.

**Say:**
> "Embeddings come from all-MiniLM-L6-v2. It runs locally, gives 384-dimensional vectors, and costs nothing. Vectors are normalised and stored in a FAISS IndexFlatIP, so search is exact cosine similarity. With 155 vectors, exact search takes well under a millisecond. The index is saved with a hash of the catalogue and rebuilt automatically if the catalogue changes."

**Challenge — say:**
> "My challenge is these two import lines. The app crashed with a segmentation fault, exit code 139, on its first search. I reduced it to a ten-line script and found that faiss and PyTorch each bundle their own OpenMP library; on macOS, importing faiss first breaks PyTorch. Importing torch before faiss fixes it, and the comment explains why so nobody reorders them."

### 2c. Filtered search (6:55–7:25)

**Screen:** `src/advisor/retrieval/search.py`, `contextual_query`, then `check_filters`.

**Say:**
> "`contextual_query` adds the remembered category and preferences to a vague follow-up before embedding it. `check_filters` applies the remembered criteria (income, age, fee and balance limits, tenure) and records *why* each product was excluded, so the assistant can explain itself."

### 2d. Live run: UC1 + out-of-catalogue (7:25–8:35)

**Terminal:**
```bash
python -m advisor.cli --session rec-keerthi --trace
```
1. `I want a credit card with airport lounge access for travel`
   - **Say:** "The words don't need to match exactly. The top results are the two travel cards with lounge access, each cited with its product ID."
2. `Do you offer loans against gold jewellery?`
   - **Say:** "We have no gold loans. The word 'loans' moves the search to the loan family, but the best similarity is below our 0.45 threshold, so instead of showing loosely related loans it says it can't find it. I calibrated that threshold in experiment E1."
3. `/quit`

### ~~2e. Tests and experiment (8:35–9:15)~~ SKIP

```bash
python -m pytest -q tests/test_retrieval.py
```
**Screen:** then open `evidence/experiments/results.md`, section E1.

**Say:**
> "My tests cover catalogue validation, chunking, persistence, semantic ranking, filters and exclusion reasons. In experiment E1, on 30 labelled queries, the right product was first 93% of the time and in the top three every time. The threshold sweep shows 0.45 rejects all 15 out-of-catalogue queries."

---

## Part 3 — L5 memory (9:15–13:15) · Ruchika

### 3a. Introduction and the store (9:15–10:05)

**Screen:** `src/advisor/memory/store.py`, the `SCHEMA` string.

**Say:**
> "I'm Lanjewar Ruchika Murlidhar, 2025ab05091. This is the L5 memory module: `store.py`, `extractor.py` and `references.py`.
> Memory is a SQLite database with two kinds of memory. Long-term: the `profile` table holds the user's criteria, and `profile_events` is an audit trail of every set, update and forget. Short-term: `working_state` holds the last shortlist and the product in focus, and `turns` holds the dialogue, which gives the LLM a six-message window. Because it's a file, memory survives restarting the application."

### 3b. Extraction and references (10:05–10:45)

**Screen:** `extractor.py` (`extract`, `_income`), then `references.py` (`resolve`).

**Say:**
> "`extract` turns sentences into slots: incomes in any form ('60k per month', '12 lakh per annum', '9 LPA') become monthly rupees; it tells age apart from tenure; and it captures limits like 'no annual fee' and preferences like 'lounge'. I used rules because extraction decides what is remembered and filtered, so it must be deterministic. `resolve` maps 'the second one', 'compare them', a product ID or 'it' onto the stored shortlist and focus."

**Challenge — say:**
> "My challenge: name matching was too eager. 'A credit card for *travel*' resolved to the Voyager *Travel* card, and 'my *salary* is 35,000 and no minimum *balance*' resolved to the Salary Account and the Balance Transfer loan. I excluded descriptor words from name matching and allowed name references only in turns that add no new criteria. Both cases are now tests."

### 3c. Live run: memory across a restart + forget (10:45–12:25)

**Terminal, run A:**
```bash
python -m advisor.cli --session rec-ruchika --trace
```
1. `I am 62 years old and retired. Show me fixed deposits for 12 months`
   - **Say:** "Age, senior status, category and tenure are written to memory, visible in the trace. Senior-citizen rates apply, and two FDs are excluded because they don't offer 12 months."
2. `/quit`
   - **Say:** "The application has now exited completely."

**Run B, same session:**
```bash
python -m advisor.cli --session rec-ruchika --trace
```
3. `hi`
   - **Say:** "A new process, and it still remembers me: 'Welcome back', with my criteria."
4. `Which one pays the highest interest?`
5. `forget my age`
   - **Say:** "The user can correct memory. The age is deleted, and the deletion is audited."
6. `what do you remember?`
7. `/quit`

**Show the database:**
```bash
sqlite3 data/memory.sqlite3 "select turn_no, key, action, new_json from profile_events where session_id='rec-ruchika';"
```
**Say:** "Here's the audit trail straight from SQLite: each criterion set in run A, then the forget."

### ~~3d. Tests and experiment (12:25–13:15)~~ SKIP

```bash
python -m pytest -q tests/test_memory.py
```
**Screen:** `evidence/experiments/results.md`, section E2.

**Say:**
> "My tests cover income normalisation, age versus tenure, limits, categories, forget and reset, persistence across store instances, the history window, and reference resolution including invalid references. In experiment E2, on 30 labelled sentences, extraction scored 0.98 F1. The first run found a real bug ('loan of 5 lakh for my wedding' wasn't recognised as a personal loan), which I fixed."

---

## Part 4 — Grounded generation and validation (13:15–17:15) · Nikitha

### 4a. Introduction and the prompt (13:15–14:05)

**Screen:** `src/advisor/generation/prompts.py`, `SYSTEM_PROMPT`.

**Say:**
> "I'm Nikitha Raj, 2024ac05644. This is response generation and output validation: `prompts.py`, `validator.py`, `generator.py` and `templates.py`.
> The local model only sees what my prompt gives it: retrieved evidence, the remembered criteria and the last six messages. The system prompt tells it to use only the evidence, cite every product with its ID, copy numbers exactly, never promise approval or give investment advice, and end with the disclaimer. Temperature is zero."

### 4b. Validator and fallback (14:05–15:05)

**Screen:** `validator.py` (the docstring listing the checks), then `generator.py`, `grounded`.

**Say:**
> "Every LLM answer goes through eight checks before the user sees it: at least one citation; every cited ID is in the evidence; every rate, fee and amount is in the evidence; no approval guarantees; no product named that isn't in the evidence; a recommendation can't call its own products excluded; 'higher' or 'lower' fee, rate or income claims must match the real figures; and it must not echo the prompt's own text. If any check fails, or the model isn't running, `grounded` shows the template answer built from the same evidence. So the worst case is a plainer answer, never a wrong one."

**Challenge — say:**
> "My challenge came in two rounds. First, the validator rejected our own template answers: the citation pattern didn't accept three-letter IDs like SAV-04, and the template quoted a section the validator hadn't been given. Second, once the local LLM was connected, reviewing the answers that had passed found false claims with real IDs and real numbers. One called a recommended account 'excluded' even though the user's income met its minimum; another said a 499-rupee card had a *higher* fee than a 750-rupee one. I added the last four checks for exactly these errors, including one for answers that echoed our prompt, and those real answers are now regression tests."

### 4c. Live run: UC3 + UC4 (15:05–16:25)

**Terminal:**
```bash
python -m advisor.cli --session rec-nikitha --trace
```
**Say while it starts:** "The start-up line confirms the local LLM: qwen2.5:3b."
1. `Show me credit cards with cashback on online shopping`
2. `My income is 30,000 a month and I want an annual fee under 800`
3. `Compare the first two`
   - **Say:** "The table is built from the catalogue data, so it's always exact. The summary below it comes from the LLM if it passed validation."
4. `What are the fees and eligibility for the second one?`
5. **Point at each trace line** and say whether it's `generator=llm` or `generator=template`. For a `template` turn: "the local model's answer failed a check, and the reason is stored in the trace."
6. `/quit`

**Optional, if time allows — show a rejected LLM answer:**
```bash
grep '"rec-nikitha"' logs/traces.jsonl | grep rejected_llm_text | tail -1 | python -m json.tool | grep -E '"fallback_reason"|"rejected_llm_text"'
```

### ~~4d. Tests (16:25–17:15)~~ SKIP

```bash
python -m pytest -q tests/test_generation.py
```
**Screen:** `evidence/test_results.md`, rows NT6 and NT7.

**Say:**
> "My tests include a fake LLM that invents a fee and a non-existent product: the validator rejects it, and the real fee is shown (that's NT7 in the test plan). NT6 points the app at an LLM endpoint that doesn't exist, and it still answers correctly from templates. All my tests pass."

---

## Part 5 — Results and close (17:15–18:00) · Ram

**Screen:** `evidence/test_results.md` (summary line), then report §7.3 Limitations.

**Say:**
> "To summarise: all six use cases were executed in the real application, and the transcripts are in the evidence folder. All 14 documented tests pass (six functional and eight negative or edge cases), along with 80 automated tests.
> Limitations we observed: the extraction rules have a fixed vocabulary; the 0.45 threshold is applied only when no product type is named; and a small local model still makes reasoning mistakes, which our validator turns into template answers.
> The code is on GitHub, tagged assignment-1, and the report lists each member's files, commits and timestamps in this video. Thank you."

---

## After recording

- [x] Note each segment's real start and end time. ✅ 2026-12-04
- [x] Upload to Microsoft Stream. **Share → People in BITS Pilani with the link can view.** Test the link in a private window with another BITS account. ✅ 2026-12-04
- [x] Paste the link into `STREAM_LINK.txt` and `report/group.json` (`stream_url`). Add the timestamps to each member's `video_segment` and to `CONTRIBUTIONS.md`. ✅ 2026-12-04
- [x] Rebuild the report: `python scripts/build_evidence.py` (or `python report/build_report.py` if the evidence is unchanged). ✅ 2026-12-04
