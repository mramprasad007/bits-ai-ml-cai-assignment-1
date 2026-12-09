# Grounded generation

Owner: Nikitha Raj (2024ac05644). Code: `src/advisor/generation/` (except `llm.py`, owned by Ram Prasad M).

This module turns retrieved product evidence into the answer the user sees. Its one rule is that **every product fact in an answer must come from the evidence the system retrieved**. The LLM is allowed to choose the wording, but it doesn't decide the facts.

## How a grounded answer is produced

The orchestrator calls `ResponseGenerator.grounded(...)` for the three actions that state product facts: `recommend`, `detail` and `compare`. It always builds a template answer first, so there is a safe answer before the LLM is asked.

```
                 evidence_block(products, evidence, profile)
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
   LLM enabled? build_messages → llm.chat      (same text is given to
              │                                 the validator)
              ▼
        validate(llm_text) ── ok ──► answer from the LLM  (generator = "llm")
              │
           failed / LLM error / LLM not configured
              ▼
        validate(template_text) ──► answer from the template  (generator = "template")
```

`GenResult` records which path was taken (`generator`), why the fallback happened (`fallback_reason`), the validator's checks, and the rejected LLM text if there was one. All of it goes into the JSONL trace for the turn.

The three possible fallback reasons are:

| `fallback_reason` | Meaning |
|---|---|
| `LLM not configured` | No LLM provider is set up, so the template answer is used directly. |
| `LLM unavailable (...)` | The LLM call failed, for example a timeout or a refused connection. |
| `LLM answer rejected by validator (...)` | The LLM answered, but at least one check failed. The failed checks are listed. |

## Files

| File | What it does |
|---|---|
| `generator.py` | `ResponseGenerator.grounded`: tries the LLM, validates it, falls back to the template. |
| `prompts.py` | The system prompt, per-task instructions, `evidence_block` and `build_messages`. |
| `validator.py` | `validate`: the output checks below. |
| `templates.py` | Deterministic answers: the fallbacks for recommend / detail / compare, plus control replies (greeting, clarification, refusals, memory view). |
| `facts.py` | `key_facts`, `money`, `eligibility_check`: one formatter for figures, shared by the prompt, the templates and the comparison table. |

## Prompt design

The LLM sees only three things: the remembered criteria, a short window of recent turns, and the evidence. The user message is built from labelled blocks, in this order:

1. `REMEMBERED USER CRITERIA`
2. `RECENT CONVERSATION` (each turn cut to 300 characters, with `[ID]` citations removed so old products aren't re-cited)
3. `EVIDENCE` (key facts plus the retrieved sections, per product)
4. `SYSTEM NOTES`
5. `TASK` (the instruction for `recommend`, `detail` or `compare`)
6. `USER MESSAGE`

Each rule in the system prompt has a validator check behind it, so a rule the model ignores is caught after generation instead of reaching the user.

## Output checks

`validate()` runs these checks on every grounded answer, whether it came from the LLM or the template. Checks 1–8 must all pass for an LLM answer to be shown.

| # | Check | Fails when |
|---|---|---|
| 1 | `citation_present` | Products were provided but the answer cites no `[PRODUCT-ID]`. |
| 2 | `citation_valid` | The answer cites an id that isn't in the evidence. |
| 3 | `numbers_grounded` | A money, percentage or lakh figure doesn't appear in the evidence or in the user's own stated numbers. "150,000" and "1.5 lakh" count as the same figure. |
| 4 | `policy` | The answer promises approval or gives investment advice. |
| 5 | `names_in_evidence` | A catalogue product is named, even without an id, but isn't in the evidence. |
| 6 | `consistent` | Recommendations only: a recommended product is also described as excluded or not eligible, including bullets under an `Excluded:` header. |
| 7 | `comparisons_true` | A "higher / lower fee, rate or income" claim contradicts the catalogue figures. |
| 8 | `no_prompt_leak` | The answer echoes prompt labels or instructions. |
| 9 | `disclaimer` | Never fails. The disclaimer line is appended if it's missing. |

Checks 5–8 were added after a run with the local model (`qwen2.5:3b`) produced answers that passed checks 1–4 but were still wrong. See `docs/CHALLENGES.md` for the story and `tests/test_generation.py` for each answer pinned as a regression test.

## Why one formatter matters

`facts.money` always writes amounts as `<n> rupees`, and the same `key_facts` output is used in the prompt's evidence block, in the templates and in the comparison table. Because figures are written the same way everywhere, a figure the LLM copies from the evidence matches exactly, and the numeric check doesn't produce false failures.

## Testing

```bash
python -m pytest -q tests/test_generation.py
```

Unit and regression tests for the validator, the prompt and every branch of the generator. A stub LLM is used, so no model is needed.

```bash
python scripts/run_test_plan.py
```

The D4 test plan. NT6 (LLM unreachable) and NT7 (hallucinating LLM) exercise the fallback end to end. Results are written to `evidence/test_results.{json,md}`.

```bash
python scripts/experiments.py
```

Experiment E3 measures the validator's detection rate on corrupted versions of clean answers (31 products × 8 variants). Results are written to `evidence/experiments/results.{json,md}`.

## Adding a new check

1. Add the check in `validate()`: set `checks["<name>"]`, and append a readable message to `issues` when it fails.
2. If an LLM answer should be rejected when the check fails, add its name to the list used for `ok` at the end of `validate()`.
3. Add a test in `tests/test_generation.py` for a failing answer, and one for a similar correct answer that must still pass.
4. If the check corresponds to a prompt rule, update the rule-to-check note in `prompts.py`.
