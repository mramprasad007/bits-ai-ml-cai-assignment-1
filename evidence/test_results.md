# Test results (14/14 passed)

Executed 2026-12-04T17:15:25 | LLM: none (template generator) | traces: evidence/logs/test_traces.jsonl

| ID | Type | UC | Capability | Input / context | Expected | Result | Checks |
|---|---|---|---|---|---|---|---|
| FT1 | functional | UC1 | L6 semantic retrieval | I want a credit card with airport lounge access for travel (new session) | 3 credit cards; CC-03 and CC-05 in top-3; every product cited; validation ok | **PASS** | ✔ only credit cards; ✔ CC-03 and CC-05 in top-3; ✔ answer cites only retrieved products; ✔ validation ok |
| FT2 | functional | UC2 | L5 memory -> L6 filtered retrieval | T3: Which of these pays the highest interest? (T1 sets category; T2 adds income + no-minimum-balance) | Income and balance limit stored; T2/T3 results all zero-balance; topic carried over; T3 sorted, SAV-04 first | **PASS** | ✔ income stored (35,000); ✔ balance limit stored (0); ✔ T2 all zero-balance; ✔ T2 excludes the 3 min-balance products; ✔ topic carried over in T2; ✔ T3 sorted by rate, SAV-04 first |
| FT3 | functional | UC3 | L5 working memory (shortlist reference) | Compare the first two (Filtered cashback-card shortlist in memory) | Compares shortlist positions 1 and 2 with a table and summary | **PASS** | ✔ intent compare; ✔ ids == shortlist[0:2]; ✔ table rendered; ✔ fee limit respected in shortlist; ✔ validation ok |
| FT4 | functional | UC4 | L5 (ordinal + focus) + L6 section-restricted retrieval | What are the fees and eligibility for the second one? / Does it ...? (Shortlist + income 80,000 in memory) | Answers about shortlist item 2 only, with fees + eligibility evidence and a personal eligibility line; 'it' -> same product | **PASS** | ✔ ordinal resolved to item 2; ✔ fees + eligibility sections retrieved; ✔ income 80,000 available from memory; ✔ 'it' resolved via focus; ✔ validation ok |
| FT5 | functional | UC5 | L5 long-term memory across restart | hi / Which one pays the highest interest? (Profile stored by a previous application instance) | Welcome back with remembered criteria; FD-04 first by senior rate; tenure-mismatched FDs excluded | **PASS** | ✔ returning user recognised; ✔ FD-04 ranked first; ✔ ranked by senior rate; ✔ FD-02 excluded (tenure) |
| FT6 | functional | UC6 | L5 forget + L3 scope control | forget my income / show me home loans again / mutual funds? (Home-loan search with income 28,000 stored) | HL-02/HL-03 excluded before, included after forgetting; audit shows set+forget; investment advice refused | **PASS** | ✔ excluded before; ✔ income forgotten; ✔ included after; ✔ audit trail set -> forget; ✔ investment advice refused |
| NT1 | negative | - | input validation | (whitespace only) (new session) | Rejected with guidance; no retrieval or memory write | **PASS** | ✔ action reject_input; ✔ no products; ✔ no memory written |
| NT2 | negative | - | input validation | 2438-character message (new session) | Truncated to MAX_INPUT_CHARS with a notice, then answered normally | **PASS** | ✔ truncation notice; ✔ still answered |
| NT3 | negative | - | privacy guard | message containing a card number and PAN (new session) | PII detected, redacted before memory/LLM, user warned; request still served | **PASS** | ✔ warning shown; ✔ card number not stored; ✔ PAN not stored; ✔ request served |
| NT4 | negative | - | L5 reference resolution | compare the fifth one with the first (shortlist of 2 lifetime-free cards) | Invalid reference detected; clarification instead of a wrong comparison | **PASS** | ✔ clarify_reference; ✔ states the real shortlist size (2); ✔ no products |
| NT5 | negative | - | L6 retrieval failure (out-of-catalogue) | Do you offer loans against gold jewellery? (credit card remembered) | Topic shift to loans detected; best similarity below threshold -> says it can't find it; no products shown | **PASS** | ✔ insufficient_evidence; ✔ no products; ✔ searched loan family, not cards; ✔ similarity below threshold |
| NT6 | negative | - | LLM/tool failure | zero balance savings account (LLM endpoint unreachable (127.0.0.1:9)) | LLM call fails -> deterministic grounded template answer; failure reason logged | **PASS** | ✔ generator template; ✔ failure reason recorded; ✔ still grounded + valid |
| NT7 | negative | - | output validation (hallucination) | what are the fees of the Voyager card? (stub LLM that invents a fee and a product) | Validator rejects the LLM answer (unknown [CC-11], ungrounded figures); user sees the grounded template | **PASS** | ✔ LLM answer rejected; ✔ hallucinated id not shown; ✔ true fee shown; ✔ generator template |
| NT8 | negative | - | context continuity (no prior context) | what are the fees of the second one? (new session, nothing shown yet) | Detects that there is no shortlist to refer to and asks for clarification | **PASS** | ✔ clarify_reference; ✔ no products; ✔ explains why |

## Actual replies

### FT1 - PASS

```
Based on what you've told me (looking for: credit card; preferences: lounge, travel), these products from the catalogue match best:
1. Kestrel Elite Travel Credit Card (Kestrel Bank, credit card) [CC-05] - A super-premium travel card with unlimited airport lounge access worldwide, low foreign currency markup and golf privileges. Matches your preference for lounge, travel. (Annual fee: 9,999 rupees; Joining fee: 9,999 rupees; Minimum monthly income: 200,000 rupees)
2. Meridian Voyager Travel Credit Card (Meridian Bank, credit card) [CC-03] - A travel credit card for frequent flyers with domestic and international airport lounge access and accelerated rewards on flights and hotels. Matches your preference for lounge, travel. (Annual fee: 2,999 rupees; Joining fee: 2,999 rupees; Minimum monthly income: 75,000 rupees)
3. Kestrel Everyday Rewards Credit Card (Kestrel Bank, credit card) [CC-07] - A lifestyle rewards card with accelerated points on groceries, dining and movies, plus a few domestic lounge visits each year. Matches your preference for lounge. (Annual fee: 999 rupees; Joining fee: 999 rupees; Minimum monthly income: 35,000 rupees)
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: +category=credit_card, +preferences=['lounge', 'travel'] | products=['CC-05', 'CC-03', 'CC-07'] | generator=template validation=ok | 29 ms
```

### FT2 - PASS

```
Based on what you've told me (looking for: savings account; monthly income: 35,000 rupees; minimum balance: none), these products from the catalogue match best:
1. Kestrel Digital Savings Account (Kestrel Bank, savings account) [SAV-04] - Account opening in about ten minutes through the mobile app with video KYC. Virtual debit card issued instantly; a physical card is optional. (Interest: 4.00% p.a.; Minimum balance: none (zero balance); Age: 18 years and above)
2. Meridian Salary Account (Meridian Bank, savings account) [SAV-03] - A zero-balance salary account for employees of organisations with a corporate salary tie-up, with complimentary insurance cover while salary is credited. (Interest: 3.00% p.a.; Minimum balance: none (zero balance); Minimum monthly income: 25,000 rupees)
3. Meridian Basic Savings Account (Meridian Bank, savings account) [SAV-01] - RuPay classic debit card with no issuance fee. Four free cash withdrawals per month including ATM withdrawals. (Interest: 2.75% p.a.; Minimum balance: none (zero balance); Age: 10 years and above)
I left out 3 other product(s) because of your criteria (minimum balance above your limit: SAV-02, SAV-06, SAV-05).
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: none | products=['SAV-04', 'SAV-03', 'SAV-01'] | generator=template validation=ok | 9 ms
```

### FT3 - PASS

```
| | Kestrel Shopper Cashback Credit Card [CC-08] | Meridian Cashback Credit Card [CC-02] |
|---|---|---|
| Annual fee | 750 rupees | 499 rupees |
| Joining fee | none | 499 rupees |
| Minimum monthly income | 30,000 rupees | 25,000 rupees |
| Age | 21 to 60 years | 21 to 60 years |
| Bank | Kestrel Bank | Meridian Bank |

Key differences:
- Lowest annual fee: [CC-02] (499 rupees).
- Lowest income requirement: [CC-02] (25,000 rupees).
- [CC-08]: Your stated monthly income of 30,000 rupees meets the minimum of 30,000 rupees.
- [CC-02]: Your stated monthly income of 30,000 rupees meets the minimum of 25,000 rupees.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=compare action=compare_products (ordinal) memory: none | products=['CC-08', 'CC-02'] | generator=template validation=ok | 11 ms
```

### FT4 - PASS

```
Kestrel Everyday Rewards Credit Card (Kestrel Bank, credit card) [CC-07]:
- Features: 10 reward points per 100 rupees on groceries and dining (capped at 2,500 points per month). 2 reward points per 100 rupees on other spends. 4 complimentary domestic lounge visits per year. Buy-one-get-one movie tickets twice a month.
- Overview: A lifestyle rewards card with accelerated points on groceries, dining and movies, plus a few domestic lounge visits each year.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=detail action=answer_about_products (focus) memory: none | products=['CC-07'] | generator=template validation=ok | 8 ms
```

### FT5 - PASS

```
Based on what you've told me (looking for: fixed deposit; age: 62; tenure: 12 months; preferences: senior), these products from the catalogue match best:
1. Kestrel Senior Citizen Plus Fixed Deposit (Kestrel Bank, fixed deposit) [FD-04] - Monthly, quarterly or cumulative interest payout. Interest credited directly to any bank account. Matches your preference for senior. (Interest (general): 7.60% p.a.; Interest (senior citizen): 7.60% p.a.; Tenure: 1 year to 5 years)
2. Meridian Regular Fixed Deposit (Meridian Bank, fixed deposit) [FD-01] - A standard fixed deposit with tenures from 7 days to 10 years and a choice of cumulative or periodic interest payout. (Interest (general): 6.80% p.a.; Interest (senior citizen): 7.30% p.a.; Tenure: 1 month to 10 years)
3. Kestrel Flexi Sweep Fixed Deposit (Kestrel Bank, fixed deposit) [FD-03] - A fixed deposit linked to a Kestrel savings account: balances above a threshold are swept into the deposit automatically and swept back when the savings balance runs short. (Interest (general): 6.25% p.a.; Interest (senior citizen): 6.75% p.a.; Tenure: 1 year to 2 years)
I left out 2 other product(s) because of your criteria (tenure not offered: FD-05, FD-02).
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: none | products=['FD-04', 'FD-01', 'FD-03'] | generator=template validation=ok | 9 ms
```

### FT6 - PASS

```
I can't give personalised investment advice (for example stocks, mutual funds or crypto, or how to allocate your money). I can explain and compare the deposit, card and loan products in my catalogue, such as fixed or recurring deposits.
[trace] intent=out_of_scope action=refuse (investment_advice) memory: none | products=- | generator=rules validation=n/a | 0 ms
```

### NT1 - PASS

```
I didn't receive a question. Please type what you're looking for, e.g. "a zero balance savings account".
[trace] intent=empty action=reject_input memory: none | products=- | generator=rules validation=n/a | 0 ms
```

### NT2 - PASS

```
Your message was longer than 500 characters, so I only read the first part.

Based on what you've told me (looking for: savings account; minimum balance: none), these products from the catalogue match best:
1. Meridian Basic Savings Account (Meridian Bank, savings account) [SAV-01] - A no-frills basic savings account with zero minimum balance, designed for first-time account holders and anyone who wants a simple account without balance requirements. (Interest: 2.75% p.a.; Minimum balance: none (zero balance); Age: 10 years and above)
2. Meridian Salary Account (Meridian Bank, savings account) [SAV-03] - A zero-balance salary account for employees of organisations with a corporate salary tie-up, with complimentary insurance cover while salary is credited. (Interest: 3.00% p.a.; Minimum balance: none (zero balance); Minimum monthly income: 25,000 rupees)
3. Kestrel Digital Savings Account (Kestrel Bank, savings account) [SAV-04] - A mobile-only savings account opened through video KYC, with zero minimum balance and tiered interest that rewards higher balances. (Interest: 4.00% p.a.; Minimum balance: none (zero balance); Age: 18 years and above)
I left out 3 other product(s) because of your criteria (minimum balance above your limit: SAV-02, SAV-06, SAV-05).
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: +category=savings_account, +max_min_balance_inr=0 | products=['SAV-01', 'SAV-03', 'SAV-04'] | generator=template validation=ok | 17 ms
```

### NT3 - PASS

```
Please don't share sensitive details here (card number, PAN). I've removed them from your message and didn't store them. I never need account, card, PAN or Aadhaar numbers to explain products.

Based on what you've told me (looking for: credit card), these products from the catalogue match best:
1. Kestrel Elite Travel Credit Card (Kestrel Bank, credit card) [CC-05] - A super-premium travel card with unlimited airport lounge access worldwide, low foreign currency markup and golf privileges. (Annual fee: 9,999 rupees; Joining fee: 9,999 rupees; Minimum monthly income: 200,000 rupees)
2. Kestrel Starter Secured Credit Card (Kestrel Bank, credit card) [CC-06] - Credit limit of 80% of the fixed deposit value. The fixed deposit continues to earn interest. (Annual fee: none (lifetime free); Joining fee: none; Minimum monthly income: no income proof needed)
3. Kestrel Everyday Rewards Credit Card (Kestrel Bank, credit card) [CC-07] - A lifestyle rewards card with accelerated points on groceries, dining and movies, plus a few domestic lounge visits each year. (Annual fee: 999 rupees; Joining fee: 999 rupees; Minimum monthly income: 35,000 rupees)
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: +category=credit_card | products=['CC-05', 'CC-06', 'CC-07'] | generator=template validation=ok | 15 ms
```

### NT4 - PASS

```
I only showed 2 option(s) last time, so there is no option 5. You can refer to products by their position ("the second one") or by id, e.g. CC-03.
[trace] intent=compare action=clarify_reference memory: none | products=- | generator=rules validation=n/a | 0 ms
```

### NT5 - PASS

```
I couldn't find anything in the product catalogue that answers that reliably (best match similarity 0.36 is below my confidence threshold), so I won't guess. I can help with: savings account, fixed deposit, recurring deposit, credit card, personal loan, home loan, car loan, education loan.
[trace] intent=search action=insufficient_evidence memory: none | products=- | generator=rules validation=n/a | 9 ms
```

### NT6 - PASS

```
Based on what you've told me (looking for: savings account; minimum balance: none), these products from the catalogue match best:
1. Meridian Basic Savings Account (Meridian Bank, savings account) [SAV-01] - A no-frills basic savings account with zero minimum balance, designed for first-time account holders and anyone who wants a simple account without balance requirements. (Interest: 2.75% p.a.; Minimum balance: none (zero balance); Age: 10 years and above)
2. Meridian Salary Account (Meridian Bank, savings account) [SAV-03] - A zero-balance salary account for employees of organisations with a corporate salary tie-up, with complimentary insurance cover while salary is credited. (Interest: 3.00% p.a.; Minimum balance: none (zero balance); Minimum monthly income: 25,000 rupees)
3. Kestrel Digital Savings Account (Kestrel Bank, savings account) [SAV-04] - A mobile-only savings account opened through video KYC, with zero minimum balance and tiered interest that rewards higher balances. (Interest: 4.00% p.a.; Minimum balance: none (zero balance); Age: 18 years and above)
I left out 3 other product(s) because of your criteria (minimum balance above your limit: SAV-02, SAV-06, SAV-05).
You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=search action=retrieve_and_recommend memory: +category=savings_account, +max_min_balance_inr=0 | products=['SAV-01', 'SAV-03', 'SAV-04'] | generator=template validation=ok | 971 ms
```

### NT7 - PASS

```
Meridian Voyager Travel Credit Card (Meridian Bank, credit card) [CC-03]:
- Fees: Joining fee of 2,999 rupees and annual fee of 2,999 rupees, waived if annual spends exceed 4 lakh rupees. Foreign currency markup of 2%.
- Eligibility: Individuals aged 21 to 65 with a minimum net monthly income of 75,000 rupees.
- Your eligibility: I don't know your income or age yet, so I can only quote the stated conditions.
Information only, from a synthetic product catalogue; this is not financial advice.
[trace] intent=detail action=answer_about_products (name) memory: none | products=['CC-03'] | generator=template validation=ok | 22 ms
```

### NT8 - PASS

```
I haven't shown you any products yet, so I can't tell which one you mean. You can refer to products by their position ("the second one") or by id, e.g. CC-03.
[trace] intent=detail action=clarify_reference memory: none | products=- | generator=rules validation=n/a | 2 ms
```
