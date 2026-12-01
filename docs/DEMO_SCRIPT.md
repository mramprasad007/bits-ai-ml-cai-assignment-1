# Microsoft Stream demo plan (target 16 minutes, allowed 12–20)

Every member appears on camera or voice, names themselves, and shows **their own files**, **runs or tests their own code**, and **explains one challenge**. Record in one session. Note the timestamps and copy them into `report/group.json` (`video_segment`), `STREAM_LINK.txt` and `CONTRIBUTIONS.md`, then rebuild the report.

| Time | Presenter | What to show | Commands |
|---|---|---|---|
| 00:00–04:00 | **Ram Prasad M** (coordinator) | Project allotment (P = 28). Repo tour. Architecture figure. `orchestrator.py`: `_classify` rules, `_do_search` carry-over. Start the app. Run UC2 live and read the `[trace]` lines. Empty and over-long input (NT1/NT2). Challenge: topic carry-over. | `python -m advisor.cli --session demo-ram --trace`; `python -m pytest -q tests/test_orchestrator.py tests/test_preprocess.py tests/test_api.py` |
| 04:00–08:00 | **Keerthi Lokesh Sai Arjun** | `ingest.py` chunking, `index.py` FAISS + persistence, `search.py` filters with reasons. Run UC1, then "loans against gold jewellery" (NT5). E1 table and threshold choice. Challenge: faiss/torch segfault. | `python -m advisor.cli --session demo-keerthi --trace`; `python -m pytest -q tests/test_retrieval.py`; `python scripts/experiments.py` (E1) |
| 08:00–12:00 | **Lanjewar Ruchika Murlidhar** | `store.py` schema, `extractor.py`, `references.py`. UC5: run A, quit, run B with the same session ("Welcome back"). UC6 forget. Open the SQLite DB and show `profile_events`. E2. Challenge: name-reference false positives. | `python -m advisor.cli --session demo-ruchika --trace` (twice); `sqlite3 data/memory.sqlite3 "select * from profile_events where session_id='demo-ruchika'"`; `python -m pytest -q tests/test_memory.py` |
| 12:00–16:00 | **Nikitha Raj** | `prompts.py` system prompt, `validator.py` checks, `generator.py` fallback. UC3/UC4 compare and follow-up. With the LLM key: the LLM answer. NT6/NT7 via the test plan. E3. Challenge: validator bugs. | `python -m advisor.cli --session demo-nikitha --trace`; `python scripts/run_test_plan.py`; `python -m pytest -q tests/test_generation.py` |

Before recording: run `python scripts/build_evidence.py` once so the index and the model are cached, and close other apps to keep start-up short.
