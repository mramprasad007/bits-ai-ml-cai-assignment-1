"""Summarise the supplementary local-LLM run in evidence/llm_run/.

    python scripts/summarize_llm_run.py

Reads the traces written by run_scenarios.py / run_test_plan.py with EVIDENCE_DIR=evidence/llm_run (see
build_evidence.py --llm-run) and the manual review in evidence/llm_run/review.json, and writes
evidence/llm_run/summary.json (used by the report) and evidence/llm_run/SUMMARY.md (human-readable).

Owner: Ram Prasad M (2025aa05720) - local LLM integration and supplementary run
"""

from __future__ import annotations

import collections
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "evidence" / "llm_run"


def load(name: str) -> list[dict]:
    path = RUN / "logs" / name
    return [json.loads(line) for line in path.open()] if path.exists() else []


def reason_kind(reason: str | None) -> str:
    if not reason:
        return ""
    if reason.startswith("LLM unavailable"):
        return "LLM unavailable"
    m = re.search(r"failed: (.*)\)$", reason)
    parts = m.group(1).split("; ") if m else [reason]
    return "; ".join(re.sub(r":.*", "", p) for p in parts)


def main() -> None:
    scen, tests = load("scenario_traces.jsonl"), load("test_traces.jsonl")
    review = json.loads((RUN / "review.json").read_text()) if (RUN / "review.json").exists() else {"accepted_but_wrong": []}
    grounded = [r for r in scen if r["generator"] in ("llm", "template")]
    llm_calls = [r for r in scen if r.get("tokens")]
    reasons = collections.Counter()
    for r in grounded:
        if r["generator"] == "template":
            for k in reason_kind(r.get("fallback_reason")).split("; "):
                reasons[k] += 1
    model = next((r.get("llm_model") for r in scen if r.get("llm_model")), None)
    summary = {
        "model": model, "server": "Ollama (local, OpenAI-compatible API on localhost:11434)",
        "scenario_turns": len(scen), "grounded_turns": len(grounded),
        "llm_answer_shown": sum(r["generator"] == "llm" for r in grounded),
        "template_fallback": sum(r["generator"] == "template" for r in grounded),
        "control_turns_rules": sum(r["generator"] == "rules" for r in scen),
        "rejection_reasons": dict(reasons.most_common()),
        "shown_answers_failing_validation": sum(1 for r in scen + tests if r.get("validation") and not r["validation"]["ok"]),
        "mean_prompt_tokens": statistics.mean(r["tokens"].get("prompt") or 0 for r in llm_calls) if llm_calls else None,
        "mean_completion_tokens": statistics.mean(r["tokens"].get("completion") or 0 for r in llm_calls) if llm_calls else None,
        "mean_llm_latency_ms": statistics.mean(r["latency_ms"].get("llm", 0) for r in llm_calls) if llm_calls else None,
        "accepted_but_wrong": review["accepted_but_wrong"],
        "test_plan": json.loads((RUN / "test_results.json").read_text())["meta"] if (RUN / "test_results.json").exists() else None,
        "turns": [{"uc": r["session"], "turn": r["turn"], "user": r["user"], "generator": r["generator"],
                   "reason": reason_kind(r.get("fallback_reason")) if r["generator"] == "template" else ""} for r in scen],
    }
    (RUN / "summary.json").write_text(json.dumps(summary, indent=2))

    s = summary
    md = [f"# Supplementary run with the local LLM ({s['model']} via {s['server']})", "",
          "The official evidence in `evidence/` uses the deterministic template generator. This folder holds the same "
          "six scenarios and the test plan executed with the local LLM enabled, to show the LLM path, the eight output "
          "checks and the template fallback working.", "",
          f"- Grounded turns: {s['grounded_turns']}. LLM answer shown: **{s['llm_answer_shown']}**. Rejected by the checks, so the template was shown: **{s['template_fallback']}**.",
          f"- Control turns answered by rules (no LLM call): {s['control_turns_rules']}.",
          f"- Shown answers that failed validation: {s['shown_answers_failing_validation']}.",
          f"- Mean per LLM call: {s['mean_prompt_tokens']:.0f} prompt + {s['mean_completion_tokens']:.0f} completion tokens, {s['mean_llm_latency_ms']:.0f} ms." if llm_calls else "",
          f"- Test plan with the LLM: {s['test_plan']['passed']}/{s['test_plan']['total']} passed." if s["test_plan"] else "", "",
          "## Why answers were rejected", "", "| Check that failed | Turns |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in s["rejection_reasons"].items()]
    md += ["", "## Per turn", "", "| UC | Turn | User | Generator | Rejection reason |", "|---|---|---|---|---|"]
    md += [f"| {t['uc']} | {t['turn']} | {t['user'][:70]} | {t['generator']} | {t['reason']} |" for t in s["turns"]]
    md += ["", f"## Manual review of accepted LLM answers ({review.get('reviewed_on', '')})", "", review.get("reviewer_note", ""), ""]
    for w in s["accepted_but_wrong"]:
        md += [f"- **{w['use_case']} turn {w['turn']}** (\"{w['user']}\"): claimed \"{w['claim']}\". Fact: {w['fact']} "
               f"Not caught because: {w['why_not_caught']}"]
    md += ["", "This is why the official evidence uses the template generator: every template answer is built from the "
           "catalogue data and is correct by construction, while a 3B local model still makes qualitative errors that "
           "no id/number check can detect."]
    (RUN / "SUMMARY.md").write_text("\n".join(x for x in md if x is not None))
    print(f"{RUN / 'SUMMARY.md'}: {s['llm_answer_shown']}/{s['grounded_turns']} LLM answers shown, "
          f"{len(s['accepted_but_wrong'])} accepted-but-wrong after manual review")


if __name__ == "__main__":
    main()
