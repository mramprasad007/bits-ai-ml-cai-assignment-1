"""The six conversational use cases (D1 table) as executable scripts.

Each use case is a list of "runs"; each run is one process start of the CLI with the same session id, so UC5 can
show memory that survives an application restart.
"""

USE_CASES = [
    {
        "id": "UC1", "title": "Semantic product discovery",
        "goal": "Find credit cards that match a need described in the user's own words",
        "capability": "L6 semantic retrieval", "lessons": "L1-L3, L6",
        "prior_context": "None (new session)",
        "operation": "Extract category + preferences -> embed query -> FAISS search over section chunks -> "
                     "category filter -> preference boost -> grounded answer with [ID] citations",
        "expected": "Three credit cards with lounge/travel benefits, each cited, with fee and income facts",
        "success": "All results are credit cards; CC-03 and CC-05 in top-3; every product cited; validator ok",
        "runs": [["I want a credit card with airport lounge access for travel"]],
    },
    {
        "id": "UC2", "title": "Multi-turn criteria accumulation",
        "goal": "Narrow savings accounts as the user adds income and balance constraints over turns",
        "capability": "L5 memory + L6 retrieval", "lessons": "L1-L3, L5, L6",
        "prior_context": "Turn 1 sets the category; turn 2 adds income + 'no minimum balance'; turn 3 refers to 'these'",
        "operation": "Write income and max_min_balance=0 to the SQLite profile -> reuse last topical query -> "
                     "hard-filter by remembered criteria -> sort by interest when asked",
        "expected": "Only zero-balance accounts after turn 2 with the excluded count; turn 3 ranks by rate",
        "success": "Turn-2 results all have min_balance 0; 3 products reported as excluded; turn-3 top is SAV-04 (4.00%)",
        "runs": [["I'm looking for a savings account",
                  "My salary is 35,000 a month and I don't want to maintain a minimum balance",
                  "Which of these pays the highest interest?"]],
    },
    {
        "id": "UC3", "title": "Comparison through a conversational reference",
        "goal": "Compare two shortlisted cards without naming them",
        "capability": "L5 working memory (shortlist) + L6", "lessons": "L1-L3, L5, L6",
        "prior_context": "Turns 1-2 build a filtered cashback-card shortlist (income 30,000; fee under 800)",
        "operation": "Resolve 'the first two' against the stored shortlist -> deterministic comparison table from "
                     "structured facts -> grounded summary with eligibility verdicts",
        "expected": "Side-by-side table of shortlist positions 1 and 2 plus key differences",
        "success": "Compared ids equal shortlist[0:2]; table rows show fee, income, age; validator ok",
        "runs": [["Show me credit cards with cashback on online shopping",
                  "My income is 30,000 a month and I want an annual fee under 800",
                  "Compare the first two"]],
    },
    {
        "id": "UC4", "title": "Follow-up questions on a referenced product",
        "goal": "Ask about the fees/eligibility of 'the second one', then 'it'",
        "capability": "L5 (shortlist + focus) + L6 (section-restricted retrieval)", "lessons": "L1-L3, L5, L6",
        "prior_context": "Shortlist from a travel-card search and a stated income of 80,000",
        "operation": "Resolve ordinal -> retrieve only that product's fees + eligibility chunks -> eligibility check "
                     "against remembered income -> store focus -> resolve 'it' to the focus product",
        "expected": "Fees and eligibility of shortlist item 2 with a personal eligibility statement; then features of the same product",
        "success": "Answer cites only the referenced product; contains §fees and §eligibility facts; 'it' resolves to the same id",
        "runs": [["I want a credit card with airport lounge access for travel",
                  "My income is 80,000 a month",
                  "What are the fees and eligibility for the second one?",
                  "Does it come with lounge access?"]],
    },
    {
        "id": "UC5", "title": "Persistent memory across application restarts",
        "goal": "A senior citizen returns later and continues without repeating details",
        "capability": "L5 long-term memory (SQLite profile)", "lessons": "L1-L3, L5, L6",
        "prior_context": "Run A stores age 62, category FD, tenure 12 months; the CLI process exits; Run B is a new process",
        "operation": "Run B reads the stored profile -> greets with remembered criteria -> sorts FDs by the senior "
                     "rate -> follow-up on 'the first one' -> shows memory",
        "expected": "Welcome-back message listing the criteria; FDs ranked by senior rate; penalty answer for FD-04",
        "success": "Run B greeting contains 'age: 62'; top product FD-04 (7.60%); FD-02 and FD-05 excluded for tenure",
        "runs": [["I am 62 years old and retired. Show me fixed deposits for 12 months"],
                 ["hi", "Which one pays the highest interest?",
                  "What is the premature withdrawal penalty on the first one?", "what do you remember?"]],
    },
    {
        "id": "UC6", "title": "Memory editing and scope control",
        "goal": "User corrects remembered data and asks out-of-scope questions",
        "capability": "L5 forget/reset + L3 controlled outputs", "lessons": "L1-L3, L5",
        "prior_context": "Home-loan search with income 28,000 and age 30 stored",
        "operation": "Filter by income -> 'forget my income' deletes the slot (audited) -> re-search without the "
                     "income filter -> refuse investment advice and approval guarantees with a redirect",
        "expected": "Income-excluded loans reappear after forgetting; refusals explain what the assistant can do",
        "success": "HL-02/HL-03 excluded before and included after forgetting; both refusals triggered; no products in refusals",
        "runs": [["Show me home loans", "I earn 28,000 a month and I am 30 years old", "forget my income",
                  "show me home loans again", "Should I put my money in mutual funds instead?",
                  "Will my home loan definitely be approved?"]],
    },
]
