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
