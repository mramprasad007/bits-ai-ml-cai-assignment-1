# Experiment results

## E1 Retrieval quality (30 labelled queries) - owner Keerthi

- hit@1 = 0.93, hit@3 = 1.00, MRR = 0.96 (category filter on, as in the app)
- hit@1 without the category filter = 0.93
- best-chunk similarity: in-scope min 0.328 / mean 0.525; out-of-scope max 0.430 / mean 0.285

| threshold | in-scope accepted | out-of-scope rejected |
|---|---|---|
| 0.30 | 1.00 | 0.53 |
| 0.35 | 0.97 | 0.73 |
| 0.40 | 0.90 | 0.87 |
| 0.45 | 0.87 | 1.00 |
| 0.50 | 0.67 | 1.00 |
| 0.55 | 0.37 | 1.00 |
| 0.60 | 0.20 | 1.00 |

Queries where the first result was not relevant:

- "FD where I can withdraw part of the money without penalty" -> top3 ['FD-05', 'FD-01', 'FD-03'], first relevant at rank 3
- "move my existing home loan to a cheaper bank" -> top3 ['HL-01', 'HL-03', 'HL-02'], first relevant at rank 2

## E2 Criteria extraction (30 labelled utterances) - owner Ruchika

- slot precision = 0.98, recall = 0.98, F1 = 0.98, exact match = 0.93

- miss: "I am 62 and retired" gold={'age': 62, 'senior_citizen': True} predicted={'age': 62, 'senior_citizen': True, 'preferences': ['senior']}
- miss: "deposit 2 lakh for 12 months" gold={'amount_inr': 200000, 'tenure_months': 12, 'category': 'fixed_deposit'} predicted={'tenure_months': 12, 'amount_inr': 200000}

## E3 Output-validator detection (31 products x 8 variants) - owner Nikitha

| variant | n | flagged | rate |
|---|---|---|---|
| clean (false-positive check) | 31 | 0 | 0.00 |
| number_changed | 30 | 30 | 1.00 |
| wrong_product_cited | 31 | 31 | 1.00 |
| citation_removed | 31 | 31 | 1.00 |
| approval_guarantee | 31 | 31 | 1.00 |
| recommended_called_excluded | 31 | 31 | 1.00 |
| other_product_named | 31 | 31 | 1.00 |
| prompt_echoed | 31 | 31 | 1.00 |

(For the clean variant the rate is the false-positive rate and should be 0.)

## E4 Latency (22 scenario turns) - owner Ram Prasad

| stage | n | mean ms | p50 ms | p95 ms | max ms |
|---|---|---|---|---|---|
| preprocess | 22 | 0.1 | 0.0 | 0.2 | 0.3 |
| memory | 22 | 2.0 | 0.7 | 6.1 | 7.8 |
| retrieval | 17 | 11.5 | 10.6 | 15.4 | 17.4 |
| generation | 17 | 0.6 | 0.6 | 0.9 | 1.0 |
| total | 22 | 14.2 | 11.9 | 29.0 | 40.8 |

Startup (catalogue + index + embedding model): mean 4789 ms over 7 CLI starts.

Generators used: {'rules': 5, 'template': 17}