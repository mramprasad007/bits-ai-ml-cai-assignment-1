# Contributions: Group 83, CAI A1 Phase I (P28)

Each member owns one module, its unit tests and one experiment. The demo timestamps refer to the Microsoft Stream recording in `STREAM_LINK.txt`. Commit IDs must be real commits by that member on the listed files; `report/build_report.py` fills them from `git log` once `git_author` is set in `report/group.json`.

| Member | Reg. No. | Technical responsibility | Source files / functions | Tests | Experiment | Commit IDs | Video |
|---|---|---|---|---|---|---|---|
| Ram Prasad M (coordinator) | 2025aa05720 | L1–L3 workflow: preprocessing and PII redaction, intent rules, goal/action loop, topic carry-over, traces, CLI, API; local LLM integration (Ollama + qwen2.5:3b, LLM client, `.env` config, supplementary LLM run and its manual review) | `orchestrator.py` (`Advisor.chat`, `_classify`, `_do_search`, `_do_detail`, `_do_compare`, `_finish`), `preprocess.py` (`preprocess`), `cli.py`, `api.py`, `config.py`, `generation/llm.py` (`LLMClient`), `scripts/build_evidence.py` (`--llm-run`), `scripts/summarize_llm_run.py`, `evidence/llm_run/review.json` | `test_orchestrator.py`, `test_preprocess.py`, `test_api.py` | E4 latency per stage; supplementary local-LLM run | [f87a95f](https://github.com/mramprasad007/bits-ai-ml-cai-assignment-1/commit/f87a95f) | 00:00–14:48 |
| Keerthi Lokesh Sai Arjun | 2025aa05722 | L6 retrieval: catalogue validation, section chunking, MiniLM embeddings, FAISS index persistence, filtered search, follow-up evidence | `retrieval/ingest.py` (`load_catalogue`, `build_chunks`), `retrieval/index.py` (`VectorIndex`), `retrieval/search.py` (`ProductSearcher.search`, `check_filters`, `product_evidence`), `data/catalogue/products.json` | `test_retrieval.py` | E1 hit@k / MRR + threshold sweep | - | - |
| Lanjewar Ruchika Murlidhar | 2025ab05091 | L5 memory: SQLite store (profile, audit, working state, turns), criteria extraction, reference resolution | `memory/store.py` (`MemoryStore`), `memory/extractor.py` (`extract`, `describe_profile`), `memory/references.py` (`resolve`) | `test_memory.py` | E2 extraction precision / recall | - | - |
| Nikitha Raj | 2024ac05644 | Grounded generation: prompts for the local LLM, output validator (8 checks), generator with template fallback, templates, test-plan harness | `generation/prompts.py`, `validator.py` (`validate`), `generator.py` (`ResponseGenerator.grounded`), `templates.py`, `facts.py`, `scripts/run_test_plan.py` | `test_generation.py`, test plan FT/NT | E3 validator detection rate | [f344f90](https://github.com/mramprasad007/bits-ai-ml-cai-assignment-1/commit/f344f90) | 14:48–18:49 |

## Technical challenge resolved by each member

See `docs/CHALLENGES.md`.

