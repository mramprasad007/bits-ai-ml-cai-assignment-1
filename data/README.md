# Data card: synthetic banking product catalogue

- **File:** `catalogue/products.json` (version 1.0, as of 2026-11-30)
- **Provenance:** written by the group for this assignment. The field structure (overview, features, interest, fees, eligibility) follows how public retail-bank product pages are organised. **All bank names (Meridian Bank, Kestrel Bank), product names, rates, fees and conditions are fictional.** They describe no real bank or product.
- **Contents:** 31 products in 8 categories: savings_account 6, fixed_deposit 5, recurring_deposit 2, credit_card 8, personal_loan 3, home_loan 3, car_loan 2, education_loan 2.
- **Fields per product:**
  - `id` and the headline numbers used by the filters: `rate_pct`, `senior_rate_pct`, `annual_fee_inr`, `joining_fee_inr`, `min_balance_inr`, `min_monthly_income_inr`, `min_age`/`max_age`, `tenure_min_months`/`tenure_max_months`, `min_amount_inr`/`max_amount_inr`
  - `tags`
  - five text `sections`, which are what gets embedded and retrieved
- **Personal data:** none. Conversation memory stores only the criteria a user types (with card, account, PAN, Aadhaar, phone and e-mail patterns redacted first).
- **Index:** `data/index/` is generated at first start (155 section chunks, all-MiniLM-L6-v2, FAISS IndexFlatIP). It is rebuilt automatically when this file changes (SHA-256 check).
- **Licence / use:** for coursework demonstration only. Not financial information.
