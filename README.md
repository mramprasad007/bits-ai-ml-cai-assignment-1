# Banking Product Information Advisor

Conversational AI (S1-26_AIMLCZG521), Assignment 1 Phase I. Group 83, project **P28**.

A context-aware conversational assistant that answers questions about retail banking products (savings accounts, fixed and recurring deposits, credit cards, personal/home/car/education loans) from an indexed product catalogue. It **remembers the user's criteria** across turns and across application restarts (L5 memory), and it **retrieves product sections by meaning** (L6 semantic retrieval) to give answers that cite their source products. An explicit goal/action loop (L1–L3) handles each turn: input validation, intent rules, action selection, LLM or template generation, and output validation.

> The catalogue is **synthetic**: two fictional banks, 31 products, fictional rates and fees. Nothing here is financial advice.

## Architecture

![architecture](docs/architecture.svg)

| Layer | Module | Owner |
|---|---|---|
| Input validation and PII redaction, intent rules, goal/action loop, CLI, API; local LLM integration (Ollama + qwen2.5:3b, LLM client, supplementary LLM run) | `src/advisor/preprocess.py`, `orchestrator.py`, `cli.py`, `api.py`, `generation/llm.py`, `scripts/summarize_llm_run.py` | Ram Prasad M (2025aa05720) |
| L6 retrieval: chunking, MiniLM embeddings, FAISS, filtered search | `src/advisor/retrieval/` | Keerthi Lokesh Sai Arjun (2025aa05722) |
| L5 memory: SQLite profile + audit, working memory, extraction, references | `src/advisor/memory/` | Lanjewar Ruchika Murlidhar (2025ab05091) |
| Grounded generation: prompts, validator, generator with fallback, templates | `src/advisor/generation/` (except `llm.py`) | Nikitha Raj (2024ac05644) |

Per-turn flow (see `docs/components.svg`):

1. preprocess
2. read memory
3. extract criteria and write memory
4. classify intent
5. take one action (search / detail / compare / memory op / control)
6. generate (LLM or template)
7. validate (citations, grounded numbers, policy)
8. persist the turn and the JSONL trace

## Prerequisites

- Python 3.10–3.12 (developed on 3.11, macOS arm64)
- About 1 GB of disk for torch and the embedding model. The first start downloads `sentence-transformers/all-MiniLM-L6-v2` (~90 MB) from Hugging Face.
- Optional LLM for answer wording. The app supports a **local LLM: `qwen2.5:3b` served by [Ollama](https://ollama.com) on the laptop**, with no cloud API and no key. The official evidence uses the template generator; the LLM run is in `evidence/llm_run/`. Any OpenAI-compatible provider (OpenAI, Groq, Gemini) also works through `.env`. **Without any LLM the app still works**: it uses its deterministic, grounded template generator, and it falls back to it automatically whenever Ollama isn't running.

## Setup

```bash
python3.11 -m venv .venv && source .venv/bin/activate     # or: conda create -n cai-a1 python=3.11 && conda activate cai-a1
pip install -r requirements.txt
pip install -e .
cp .env.example .env        # optional LLM settings (see below)
```

### Optional: local LLM with Ollama (supplementary evidence in `evidence/llm_run/`)

```bash
ollama serve                 # keep running in its own terminal
ollama pull qwen2.5:3b       # one-time, ~1.9 GB
```

In `.env`:
```
LLM_PROVIDER=openai          # = "OpenAI-compatible API"; Ollama provides one, OpenAI's service is not used
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama           # placeholder; Ollama ignores it
LLM_MODEL=qwen2.5:3b
LLM_TIMEOUT_S=60
```

## Run

```bash
python -m advisor.cli --session alice --trace     # chat; reuse --session alice later to continue with remembered criteria
uvicorn advisor.api:app --port 8000               # HTTP API
curl -s localhost:8000/chat -H 'content-type: application/json' \
     -d '{"session_id":"alice","message":"zero balance savings account"}'
curl -s localhost:8000/memory/alice
```

CLI commands: `/memory`, `/reset`, `/help`, `/quit`. `--no-llm` forces the template generator.

### Expected input and output

```
You: I want a credit card with airport lounge access for travel
Advisor: Based on what you've told me (looking for: credit card; preferences: lounge, travel), these products ...
1. Kestrel Elite Travel Credit Card (Kestrel Bank, credit card) [CC-05] - ... (Annual fee: 9,999 rupees; ...)
...
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: +category=credit_card, +preferences=['lounge', 'travel'] | products=['CC-05', 'CC-03', 'CC-07'] | generator=template validation=ok | 19 ms
You: My income is 80,000 a month
You: Compare the first two
You: What are the fees and eligibility for the second one?
```

## Tests and evidence

```bash
python -m pytest -q                 # 71 unit / integration tests (real index, temp memory DB)
python scripts/build_evidence.py    # regenerates everything below and the report
```

| Output | Produced by |
|---|---|
| `evidence/transcripts/UC1..UC6.txt`: unedited CLI transcripts of the 6 use cases | `scripts/run_scenarios.py` |
| `evidence/test_results.{json,md}`: 6 functional + 8 negative/edge tests with checks | `scripts/run_test_plan.py` |
| `evidence/experiments/results.{json,md}`: E1 retrieval, E2 extraction, E3 validator, E4 latency | `scripts/experiments.py` |
| `evidence/logs/*.jsonl`: per-turn traces (intent, action, memory changes, filters, similarity, validation, latency) | the app |
| `evidence/pytest_output.txt` | pytest |
| `evidence/llm_run/`: the same scenarios and test plan with the local LLM, plus `SUMMARY.md` and the manual review | `python scripts/build_evidence.py --llm-run` |
| `report/Group_83_A1_PhaseI_Report.pdf` | `report/build_report.py` |

## Limitations

- Criteria extraction is rule-based. Phrasings outside its patterns are not remembered (E2 exact match 0.93).
- The out-of-catalogue threshold (0.45) is applied only when no category is named in the turn, because at 0.45 some category-less in-scope queries would be rejected (E1 sweep).
- No EMI, return or fee-waiver calculations. Answers quote catalogue figures only.
- Static synthetic data. Session ids are not authenticated (demo data only).
- See report §7.3 for the full list of observed failure modes.

## Team ownership

See [CONTRIBUTIONS.md](CONTRIBUTIONS.md) for the four-member contribution matrix, owned files, experiments and challenges. The Microsoft Stream link is in [STREAM_LINK.txt](STREAM_LINK.txt).

## Repository layout

```
src/advisor/        application (orchestrator, preprocess, cli, api, config, memory/, retrieval/, generation/)
data/catalogue/     synthetic product catalogue (data card: data/README.md)
tests/              pytest suite (one file per module + end-to-end + API)
scripts/            scenarios, test plan, experiments, build_evidence, package_submission
evidence/           transcripts, test results, experiments, traces
docs/               diagrams, challenges, demo script
report/             report builder, group.json, PDF
```
