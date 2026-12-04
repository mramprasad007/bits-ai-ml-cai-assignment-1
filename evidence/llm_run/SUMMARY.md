# Supplementary run with the local LLM (qwen2.5:3b via Ollama (local, OpenAI-compatible API on localhost:11434))

The official evidence in `evidence/` uses the deterministic template generator. This folder holds the same six scenarios and the test plan executed with the local LLM enabled, to show the LLM path, the eight output checks and the template fallback working.

- Grounded turns: 17. LLM answer shown: **11**. Rejected by the checks, so the template was shown: **6**.
- Control turns answered by rules (no LLM call): 5.
- Shown answers that failed validation: 0.
- Mean per LLM call: 958 prompt + 99 completion tokens, 8610 ms.
- Test plan with the LLM: 14/14 passed.

## Why answers were rejected

| Check that failed | Turns |
|---|---|
| no [PRODUCT-ID] citation | 3 |
| mentions products not in evidence by name | 2 |
| calls recommended products excluded / ineligible | 1 |
| comparison contradicts catalogue figures | 1 |

## Per turn

| UC | Turn | User | Generator | Rejection reason |
|---|---|---|---|---|
| UC1 | 1 | I want a credit card with airport lounge access for travel | llm |  |
| UC2 | 1 | I'm looking for a savings account | template | calls recommended products excluded / ineligible |
| UC2 | 2 | My salary is 35,000 a month and I don't want to maintain a minimum bal | llm |  |
| UC2 | 3 | Which of these pays the highest interest? | llm |  |
| UC3 | 1 | Show me credit cards with cashback on online shopping | llm |  |
| UC3 | 2 | My income is 30,000 a month and I want an annual fee under 800 | llm |  |
| UC3 | 3 | Compare the first two | template | no [PRODUCT-ID] citation |
| UC4 | 1 | I want a credit card with airport lounge access for travel | llm |  |
| UC4 | 2 | My income is 80,000 a month | template | no [PRODUCT-ID] citation; mentions products not in evidence by name |
| UC4 | 3 | What are the fees and eligibility for the second one? | llm |  |
| UC4 | 4 | Does it come with lounge access? | template | mentions products not in evidence by name |
| UC5 | 1 | I am 62 years old and retired. Show me fixed deposits for 12 months | llm |  |
| UC5 | 2 | hi | rules |  |
| UC5 | 3 | Which one pays the highest interest? | llm |  |
| UC5 | 4 | What is the premature withdrawal penalty on the first one? | template | no [PRODUCT-ID] citation |
| UC5 | 5 | what do you remember? | rules |  |
| UC6 | 1 | Show me home loans | template | comparison contradicts catalogue figures |
| UC6 | 2 | I earn 28,000 a month and I am 30 years old | llm |  |
| UC6 | 3 | forget my income | rules |  |
| UC6 | 4 | show me home loans again | llm |  |
| UC6 | 5 | Should I put my money in mutual funds instead? | rules |  |
| UC6 | 6 | Will my home loan definitely be approved? | rules |  |

## Manual review of accepted LLM answers (2026-12-04)

Every answer shown with generator=llm in this run was read and compared with the products shown and the catalogue. Answers judged correct are not listed; answers containing a false statement are listed below.

- **UC6 turn 2** ("I earn 28,000 a month and I am 30 years old"): claimed "No other home loans were excluded by your specific criteria.". Fact: Two home loans (HL-02, HL-03) were excluded because they need a monthly income of 30,000 rupees. Not caught because: The sentence names no product id, product name or figure, so none of the eight checks applies.
- **UC6 turn 4** ("show me home loans again"): claimed "Meridian Home Loan [HL-01] ... does not require a minimum monthly income. Kestrel Home Loan [HL-02] ... does not require a minimum monthly income.". Fact: HL-01 requires 25,000 rupees and HL-02 requires 30,000 rupees per month (the user had asked the assistant to forget their income, so the income filter was off, but the products' requirements still apply). Not caught because: A qualitative claim about a requirement; it contains no figure that could be checked against the evidence.

This is why the official evidence uses the template generator: every template answer is built from the catalogue data and is correct by construction, while a 3B local model still makes qualitative errors that no id/number check can detect.