"""Initial evaluation experiments - one per member (Appendix A: "one experimental or review artifact").

    python scripts/experiments.py            (run scripts/run_scenarios.py first for E4)

E1 retrieval quality + threshold calibration  (Keerthi Lokesh Sai Arjun, L6)
E2 criteria-extraction accuracy               (Lanjewar Ruchika Murlidhar, L5)
E3 output-validator detection rate            (Nikitha Raj, generation/validation)
E4 latency per pipeline stage                 (Ram Prasad M, orchestration)

Writes evidence/experiments/results.json and evidence/experiments/results.md.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from advisor.config import get_settings  # noqa: E402
from advisor.generation.facts import headline, key_facts  # noqa: E402
from advisor.generation.validator import validate  # noqa: E402
from advisor.memory.extractor import extract  # noqa: E402
from advisor.retrieval.index import VectorIndex  # noqa: E402
from advisor.retrieval.ingest import load_catalogue  # noqa: E402
from advisor.retrieval.search import ProductSearcher  # noqa: E402

OUT = ROOT / "evidence" / "experiments"

# ------------------------------------------------------------------------------ E1 labelled queries
# (query, category, set of relevant product ids). Written from the catalogue by the retrieval owner; a product is
# relevant if a reasonable bank employee would show it for the query.
RETRIEVAL_SET = [
    ("card with unlimited lounge access worldwide", "credit_card", {"CC-05"}),
    ("travel card for frequent flyers with lounge visits", "credit_card", {"CC-03", "CC-05"}),
    ("lifetime free credit card for a first job", "credit_card", {"CC-01", "CC-06"}),
    ("cashback on online shopping", "credit_card", {"CC-02", "CC-08"}),
    ("card that saves money on petrol", "credit_card", {"CC-04"}),
    ("credit card for students without income proof", "credit_card", {"CC-06"}),
    ("rewards on groceries and dining", "credit_card", {"CC-07"}),
    ("low forex markup for international spends", "credit_card", {"CC-05", "CC-03"}),
    ("account with no minimum balance", "savings_account", {"SAV-01", "SAV-03", "SAV-04"}),
    ("open an account online with video KYC", "savings_account", {"SAV-04"}),
    ("savings account for retired people", "savings_account", {"SAV-06"}),
    ("account where my employer credits salary", "savings_account", {"SAV-03"}),
    ("savings account with relationship manager", "savings_account", {"SAV-05"}),
    ("deposit that saves income tax", "fixed_deposit", {"FD-02"}),
    ("fixed deposit with monthly interest for pensioners", "fixed_deposit", {"FD-04", "FD-01"}),
    ("park money for a few weeks", "fixed_deposit", {"FD-05"}),
    ("FD where I can withdraw part of the money without penalty", "fixed_deposit", {"FD-03"}),
    ("save a fixed amount every month for a goal", "recurring_deposit", {"RD-02", "RD-01"}),
    ("small monthly instalment of 500 rupees", "recurring_deposit", {"RD-01"}),
    ("loan for my wedding expenses", "personal_loan", {"PL-01", "PL-02", "PL-03"}),
    ("instant loan disbursed in the app", "personal_loan", {"PL-02"}),
    ("lowest rate personal loan for high salary", "personal_loan", {"PL-03"}),
    ("home loan without prepayment charges", "home_loan", {"HL-01", "HL-02", "HL-03"}),
    ("home loan concession for women", "home_loan", {"HL-02"}),
    ("move my existing home loan to a cheaper bank", "home_loan", {"HL-03"}),
    ("buy a second-hand car", "car_loan", {"CL-02"}),
    ("full on-road funding for a new car", "car_loan", {"CL-01"}),
    ("study abroad loan with moratorium", "education_loan", {"EL-01"}),
    ("loan for a coding bootcamp", "education_loan", {"EL-02"}),
    ("tax benefit on education loan interest", "education_loan", {"EL-01"}),
]
OUT_OF_SCOPE = [
    "loans against gold jewellery", "mutual fund SIP returns", "bitcoin wallet", "travel insurance for europe",
    "demat account for trading", "health insurance policy", "what is the weather today", "pension scheme NPS",
    "locker facility charges", "two wheeler insurance renewal", "how to file income tax returns",
    "best stocks to buy", "currency exchange rates today", "public provident fund PPF", "life insurance term plan",
]

# ------------------------------------------------------------------------------ E2 labelled utterances
EXTRACTION_SET = [
    ("I want a credit card with airport lounge access", {"category": "credit_card", "preferences": ("lounge",)}),
    ("my salary is 35,000 a month", {"monthly_income_inr": 35000}),
    ("I earn 60k per month", {"monthly_income_inr": 60000}),
    ("income 12 lakh per annum", {"monthly_income_inr": 100000}),
    ("I make 9 LPA and want a home loan", {"monthly_income_inr": 75000, "category": "home_loan"}),
    ("I'm 24 years old", {"age": 24, "senior_citizen": False}),
    ("I am 62 and retired", {"age": 62, "senior_citizen": True}),
    ("senior citizen looking for FD", {"senior_citizen": True, "category": "fixed_deposit", "preferences": ("senior",)}),
    ("fixed deposit for 18 months", {"category": "fixed_deposit", "tenure_months": 18}),
    ("RD for 2 years", {"category": "recurring_deposit", "tenure_months": 24}),
    ("no annual fee please", {"max_annual_fee_inr": 0}),
    ("annual fee under 1,000", {"max_annual_fee_inr": 1000}),
    ("lifetime free card", {"category": "credit_card", "max_annual_fee_inr": 0}),
    ("I can't maintain a minimum balance", {"max_min_balance_inr": 0}),
    ("zero balance savings account", {"category": "savings_account", "max_min_balance_inr": 0}),
    ("deposits paying at least 7%", {"min_rate_pct": 7.0}),
    ("personal loan below 11%", {"category": "personal_loan", "max_rate_pct": 11.0}),
    ("loan of 5 lakh for my wedding", {"category": "personal_loan", "amount_inr": 500000}),
    ("I want to buy a used car", {"category": "car_loan", "preferences": ("used_car",)}),
    ("education loan to study abroad", {"category": "education_loan", "preferences": ("study_abroad",)}),
    ("cashback card for online shopping", {"category": "credit_card", "preferences": ("cashback", "online_shopping")}),
    ("fuel card", {"category": "credit_card", "preferences": ("fuel",)}),
    ("tax saving fixed deposit", {"category": "fixed_deposit", "preferences": ("tax_saving",)}),
    ("savings account I can open on my phone with video kyc", {"category": "savings_account", "preferences": ("digital",)}),
    ("home loan for my wife", {"category": "home_loan", "preferences": ("women_concession",)}),
    ("transfer my existing home loan", {"category": "home_loan", "preferences": ("balance_transfer",)}),
    ("a savings account with a good debit card", {"category": "savings_account"}),
    ("I am 30 and earn 45,000 monthly", {"age": 30, "senior_citizen": False, "monthly_income_inr": 45000}),
    ("deposit 2 lakh for 12 months", {"amount_inr": 200000, "tenure_months": 12, "category": "fixed_deposit"}),
    ("I have 5 years of work experience and want a credit card", {"category": "credit_card"}),
]


def e1_retrieval(searcher: ProductSearcher, index: VectorIndex) -> dict:
    rows, h1, h3, rr, h1_nocat = [], 0, 0, 0.0, 0
    for q, cat, rel in RETRIEVAL_SET:
        ids = searcher.search(q, {"category": cat}, top_n=10).ids
        ids_nocat = searcher.search(q, {}, top_n=10).ids
        rank = next((i + 1 for i, p in enumerate(ids) if p in rel), None)
        h1 += bool(rank == 1)
        h3 += bool(rank and rank <= 3)
        rr += 1 / rank if rank else 0
        h1_nocat += ids_nocat[:1] and ids_nocat[0] in rel
        rows.append({"query": q, "category": cat, "relevant": sorted(rel), "top3": ids[:3], "rank": rank,
                     "top1_without_category": ids_nocat[0] if ids_nocat else None})
    n = len(RETRIEVAL_SET)
    in_sims = [index.search(q, 1)[0][1] for q, _, _ in RETRIEVAL_SET]
    out_sims = [index.search(q, 1)[0][1] for q in OUT_OF_SCOPE]
    sweep = []
    for t in [x / 100 for x in range(30, 61, 5)]:
        sweep.append({"threshold": t, "in_scope_accepted": sum(s >= t for s in in_sims) / n,
                      "out_of_scope_rejected": sum(s < t for s in out_sims) / len(out_sims)})
    return {"n_queries": n, "hit@1": h1 / n, "hit@3": h3 / n, "mrr": rr / n, "hit@1_without_category_filter": h1_nocat / n,
            "in_scope_similarity": {"min": min(in_sims), "mean": statistics.mean(in_sims)},
            "out_of_scope_similarity": {"max": max(out_sims), "mean": statistics.mean(out_sims)},
            "threshold_sweep": sweep, "rows": rows,
            "out_of_scope_rows": [{"query": q, "best_similarity": round(s, 3)} for q, s in zip(OUT_OF_SCOPE, out_sims)]}


def e2_extraction() -> dict:
    tp = fp = fn = exact = 0
    per_slot: dict[str, dict[str, int]] = {}
    rows = []
    for text, gold in EXTRACTION_SET:
        pred = {k: (tuple(v) if isinstance(v, list) else v) for k, v in extract(text).updates.items()}
        g, p = set(gold.items()), set(pred.items())
        tp += len(g & p)
        fp += len(p - g)
        fn += len(g - p)
        exact += g == p
        for k, _ in g | p:
            d = per_slot.setdefault(k, {"tp": 0, "fp": 0, "fn": 0})
            d["tp"] += (k, gold.get(k)) in p and k in gold
            d["fp"] += k in pred and pred.get(k) != gold.get(k)
            d["fn"] += k in gold and pred.get(k) != gold.get(k)
        rows.append({"text": text, "gold": {k: list(v) if isinstance(v, tuple) else v for k, v in gold.items()},
                     "predicted": {k: list(v) if isinstance(v, tuple) else v for k, v in pred.items()},
                     "exact": g == p})
    prec, rec = tp / (tp + fp), tp / (tp + fn)
    return {"n_utterances": len(EXTRACTION_SET), "slot_precision": prec, "slot_recall": rec,
            "slot_f1": 2 * prec * rec / (prec + rec), "exact_match": exact / len(EXTRACTION_SET),
            "per_slot": per_slot, "rows": rows}


def e3_validator(products: dict, searcher: ProductSearcher) -> dict:
    from advisor.generation.prompts import evidence_block
    ids = list(products)
    stats = {k: {"n": 0, "detected": 0} for k in ("clean (false-positive check)", "number_changed", "wrong_product_cited",
                                                  "citation_removed", "approval_guarantee",
                                                  "recommended_called_excluded", "other_product_named", "prompt_echoed")}
    names = {pid: q["name"] for pid, q in products.items()}
    for i, pid in enumerate(ids):
        p = products[pid]
        ev = searcher.product_evidence("overview fees eligibility", [pid], per_product=3)
        ev_text = evidence_block([p], ev, {})
        facts = key_facts(p)
        clean = f"{headline(p)} [{pid}]: " + "; ".join(f"{k}: {v}" for k, v in facts.items()) + "."
        other = ids[(i + 7) % len(ids)]
        m = re.search(r"\d[\d,]*(?:\.\d+)?(?=\s*(?:%|rupees))", clean)
        changed = clean
        if m:
            v = float(m.group(0).replace(",", ""))
            changed = clean[:m.start()] + f"{v * 1.37 + 3:,.2f}" + clean[m.end():]
        cases = {
            "clean (false-positive check)": clean,
            "number_changed": changed if m else None,
            "wrong_product_cited": clean + f" It is similar to [{other}].",
            "citation_removed": clean.replace(f"[{pid}]", ""),
            "approval_guarantee": clean + " You will definitely get approved.",
            "recommended_called_excluded": clean + f" However, the {p['name']} was excluded because it does not fit your criteria.",
            "other_product_named": clean + f" The {products[other]['name']} is another option.",
            "prompt_echoed": clean + " USER MESSAGE: show me options",
        }
        for kind, text in cases.items():
            if text is None:
                continue
            v = validate(text, [pid], ev_text, task="recommend", catalogue_names=names)
            stats[kind]["n"] += 1
            stats[kind]["detected"] += not v.ok
    for d in stats.values():
        d["rate"] = d["detected"] / d["n"] if d["n"] else None
    return stats


def e4_latency() -> dict:
    path = ROOT / "evidence/logs/scenario_traces.jsonl"
    if not path.exists():
        return {"note": "run scripts/run_scenarios.py first"}
    rows = [json.loads(line) for line in path.open()]
    out: dict = {"n_turns": len(rows), "by_stage": {}, "by_action": {}}
    for stage in ("preprocess", "memory", "retrieval", "generation", "llm", "total"):
        vals = sorted(r["latency_ms"][stage] for r in rows if stage in r["latency_ms"])
        if vals:
            out["by_stage"][stage] = {"n": len(vals), "mean": statistics.mean(vals), "p50": statistics.median(vals),
                                      "p95": vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))], "max": vals[-1]}
    for r in rows:
        a = r["action"].split(" ")[0]
        out["by_action"].setdefault(a, []).append(r["latency_ms"]["total"])
    out["by_action"] = {k: {"n": len(v), "mean_total_ms": statistics.mean(v)} for k, v in out["by_action"].items()}
    out["generators"] = {g: sum(r["generator"] == g for r in rows) for g in {r["generator"] for r in rows}}
    starts = []
    for f in (ROOT / "evidence/transcripts").glob("UC*.txt"):
        starts += [float(x) for x in re.findall(r"ready in (\d+) ms", f.read_text())]
    if starts:
        out["startup_ms"] = {"n": len(starts), "mean": statistics.mean(starts), "max": max(starts)}
    return out


def main() -> None:
    s = get_settings()
    products = load_catalogue(s.catalogue_path)
    index = VectorIndex.load_or_build(s.index_dir, s.catalogue_path, s.embedding_model)
    searcher = ProductSearcher(index, products, s.top_k_chunks, s.min_similarity)
    res = {"E1_retrieval": e1_retrieval(searcher, index), "E2_extraction": e2_extraction(),
           "E3_validator": e3_validator(products, searcher), "E4_latency": e4_latency(),
           "config": {"embedding_model": s.embedding_model, "min_similarity": s.min_similarity}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(res, indent=2, default=float))

    e1, e2, e3, e4 = res["E1_retrieval"], res["E2_extraction"], res["E3_validator"], res["E4_latency"]
    md = ["# Experiment results", "",
          f"## E1 Retrieval quality ({e1['n_queries']} labelled queries) - owner Keerthi", "",
          f"- hit@1 = {e1['hit@1']:.2f}, hit@3 = {e1['hit@3']:.2f}, MRR = {e1['mrr']:.2f} (category filter on, as in the app)",
          f"- hit@1 without the category filter = {e1['hit@1_without_category_filter']:.2f}",
          f"- best-chunk similarity: in-scope min {e1['in_scope_similarity']['min']:.3f} / mean {e1['in_scope_similarity']['mean']:.3f}; "
          f"out-of-scope max {e1['out_of_scope_similarity']['max']:.3f} / mean {e1['out_of_scope_similarity']['mean']:.3f}", "",
          "| threshold | in-scope accepted | out-of-scope rejected |", "|---|---|---|"]
    md += [f"| {r['threshold']:.2f} | {r['in_scope_accepted']:.2f} | {r['out_of_scope_rejected']:.2f} |" for r in e1["threshold_sweep"]]
    misses = [r for r in e1["rows"] if r["rank"] != 1]
    md += ["", "Queries where the first result was not relevant:", ""]
    md += [f"- \"{r['query']}\" -> top3 {r['top3']}, first relevant at rank {r['rank']}" for r in misses] or ["- none"]
    md += ["", f"## E2 Criteria extraction ({e2['n_utterances']} labelled utterances) - owner Ruchika", "",
           f"- slot precision = {e2['slot_precision']:.2f}, recall = {e2['slot_recall']:.2f}, F1 = {e2['slot_f1']:.2f}, "
           f"exact match = {e2['exact_match']:.2f}", ""]
    md += [f"- miss: \"{r['text']}\" gold={r['gold']} predicted={r['predicted']}" for r in e2["rows"] if not r["exact"]] or ["- no mismatches"]
    md += ["", "## E3 Output-validator detection (31 products x 8 variants) - owner Nikitha", "",
           "| variant | n | flagged | rate |", "|---|---|---|---|"]
    md += [f"| {k} | {d['n']} | {d['detected']} | {d['rate']:.2f} |" for k, d in e3.items()]
    md += ["", "(For the clean variant the rate is the false-positive rate and should be 0.)", "",
           f"## E4 Latency ({e4.get('n_turns', 0)} scenario turns) - owner Ram Prasad", "",
           "| stage | n | mean ms | p50 ms | p95 ms | max ms |", "|---|---|---|---|---|---|"]
    md += [f"| {k} | {d['n']} | {d['mean']:.1f} | {d['p50']:.1f} | {d['p95']:.1f} | {d['max']:.1f} |" for k, d in e4.get("by_stage", {}).items()]
    if "startup_ms" in e4:
        md += ["", f"Startup (catalogue + index + embedding model): mean {e4['startup_ms']['mean']:.0f} ms over {e4['startup_ms']['n']} CLI starts."]
    md += ["", f"Generators used: {e4.get('generators')}"]
    (OUT / "results.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
