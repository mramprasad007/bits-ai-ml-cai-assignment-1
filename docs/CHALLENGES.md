# Technical challenges resolved (one per member)

Each of these was found by running the code, not by inspection. Each entry lists how it was reproduced, the root cause, the fix, and the test that now covers it.

## Ram Prasad M: ranking drift on constraint-only turns (orchestrator)

- **Symptom.** After "I want a credit card with airport lounge access", the turn "My income is 80,000 a month" ranked a cashback card above the lounge card. The template described each card by its *eligibility* paragraph.
- **Cause.** The new utterance was embedded as the search query. Its nearest chunks are eligibility sections ("minimum net monthly income of ..."), so the topic was lost.
- **Fix.** Topic carry-over in `Advisor._do_search`. Turns that only add constraints, only ask for a ranking, or only ask for "other options" reuse the last topical query of the same category; the new constraint acts as a filter. The trace field `topic_carried_over` makes this visible.
- **Test.** `test_criteria_update_reranks_with_carried_over_topic`, and test plan FT2.
- **Related input fix.** The phone number in "call 9876543210" was labelled "account number" because that pattern ran first. The generic digit-run pattern now runs last (`test_pii_is_redacted`).

## Keerthi Lokesh Sai Arjun: segmentation fault in FAISS + torch on macOS (retrieval)

- **Symptom.** `python -m advisor.cli` exited with code 139 (SIGSEGV) right after "Loading catalogue ...".
- **Reproduction.** A 10-line script (`import faiss` then `SentenceTransformer(...).encode(...)`) crashed. The same script with the two imports swapped worked.
- **Cause.** `faiss-cpu` and `torch` each ship their own OpenMP runtime (libomp). Loading faiss's copy first leaves torch's thread pool in an invalid state on macOS arm64.
- **Fix.** `retrieval/index.py` imports `torch` at module level before `faiss`, with a comment explaining why. The FAISS-to-torch order is never reached any more.
- **Also.** `sentence-transformers` 5.x was incompatible with the shared env's `transformers` 5.24 ("Unrecognized processing class"). The project therefore pins a tested set in `requirements.txt` and uses its own environment.

## Lanjewar Ruchika Murlidhar: false-positive name references (memory)

- **Symptom 1.** "I want a credit card with airport lounge access for travel" was answered as a *detail* question about the Voyager **Travel** and Elite **Travel** cards.
- **Symptom 2.** "My salary is 35,000 a month and I don't want to maintain a minimum balance" resolved to the **Salary** Account and the Home Loan **Balance** Transfer.
- **Cause.** Name matching used every non-generic word of a product name, and descriptor words such as travel, salary and balance are also criteria words.
- **Fix.** Descriptor words are excluded from name matching in `references.STOP`. The orchestrator also allows name-based references only in turns that add no new constraints.
- **Tests.** `test_reference_resolution` ("what about the Voyager" still resolves) and `test_multi_turn_context_filters_and_reference`.
- **Experiment-driven fix.** E2 showed that "loan of 5 lakh for my wedding" set no category. The personal-loan pattern now allows words between "loan" and the purpose. First-run numbers are kept in `evidence/experiments/e2_first_run.json`.

## Nikitha Raj: the validator rejected the system's own answers (generation)

- **Symptom.** In the first scripted run, `validation=FAILED` appeared on template answers for savings accounts and for one cashback search.
- **Cause 1.** The citation pattern `[A-Z]{2}-\d{2}` did not match three-letter ids such as `[SAV-04]`, so "no citation" was reported.
- **Cause 2.** The recommendation template described products with a chunk from a *different* evidence list than the one given to the validator, so figures like "1,500 rupees" looked ungrounded.
- **Fix.** The id pattern now accepts 2–3 letters (also in `references.ID_RE`). Templates and the validator now receive the same evidence dict.
- **Tests.** `test_every_grounded_answer_passes_validation`; E3 measures 0 false positives on 31 clean answers.

### Follow-up (same owner): answers with real ids and real numbers but false claims

- **Symptom.** After switching to the local LLM (Ollama, qwen2.5:3b), two answers passed all four checks but were wrong.
  - UC2: "Meridian Salary Account [SAV-03] ... requires 25,000 which does not fit your income of 35,000". SAV-03 was a shown result, and 35,000 is above 25,000.
  - UC5: "Kestrel Flexi Sweep Fixed Deposit was excluded" for tenure. It was result #3 and offers 12 months.
- **Cause.** The validator checked *what* was cited and *which* numbers appeared, not what was claimed about them. A product named without an `[ID]` was not checked at all.
- **Fix.** Two new checks in `validate()`.
  - `names_in_evidence`: a catalogue product mentioned by name must be one of the evidence products.
  - `consistent`: for recommendations, every evidence product has already passed the user's filters, so any sentence calling one of them excluded, ineligible or not a fit is a contradiction.
- **Second round.** Reading every *accepted* answer of the next run found two more errors.
  - A shown product listed under a separate "Excluded:" header line. Fix: bullets under a negative header inherit it.
  - "Meridian Cashback [CC-02] … has a higher annual fee". Wrong: 499 is lower than 750. Fix: new `comparisons_true` check. Higher/lower claims about annual fee, joining fee, interest rate or income requirement are compared with the catalogue figures. Comparisons to something outside the answer ("than the regular savings account") are skipped.
- **Third round.** Two accepted answers ended with prompt text: "…do not name or cite the excluded products" and "USER MESSAGE: …". Fix: new `no_prompt_leak` check, and the exclusion note was reworded so it doesn't read like a line to repeat.
- **Tests.** All the real wrong answers are regression tests in `tests/test_generation.py`, plus tests that true comparisons in either word order still pass. E3 adds corruption variants for the name and contradiction checks.
