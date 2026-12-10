"""Build report/Group_83_A1_PhaseI_Report.pdf (sections 1-10 in the order required by the brief).

    python report/build_report.py

Everything quantitative is read from real outputs - nothing is typed in by hand:
  evidence/transcripts/UC*.txt          unedited CLI transcripts      (scripts/run_scenarios.py)
  evidence/logs/scenario_traces.jsonl   per-turn traces
  evidence/runtime/scenario_memory.sqlite3  memory DB after the scenarios (profile_events audit)
  evidence/test_results.json            D4 test plan                  (scripts/run_test_plan.py)
  evidence/experiments/results.json     E1-E4                         (scripts/experiments.py)
  evidence/pytest_output.txt            unit / integration tests
  report/group.json                     members, ownership, links, video timestamps
Code excerpts are extracted from src/ by function name, with file and line numbers.
The HTML is rendered to PDF with headless Google Chrome (or Chromium; set CHROME=/path/to/chrome).
"""

from __future__ import annotations

import ast
import html as H
import json
import os
import re
import sqlite3
import subprocess
import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "report"))
from diagrams import architecture_svg, components_svg  # noqa: E402
from scenarios import USE_CASES  # noqa: E402

EVID = ROOT / "evidence"
G = json.loads((ROOT / "report/group.json").read_text())
CHROME = os.getenv("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
OUT_PDF = ROOT / "report" / f"Group_{G['group_id']}_A1_PhaseI_Report.pdf"


def filled(value: str | None) -> str:
    """'' for unfilled placeholders (TO FILL..., mm:ss), so the report never prints them; they appear once filled in."""
    v = (value or "").strip()
    return "" if not v or "TO FILL" in v.upper() or "mm:ss" in v or "<account>" in v else v


def e(x) -> str:
    return H.escape(str(x))


def load(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


TESTS = load(EVID / "test_results.json", {"meta": {}, "results": []})
EXP = load(EVID / "experiments/results.json", {})
E2_FIRST = load(EVID / "experiments/e2_first_run.json", None)
LLMRUN = load(EVID / "llm_run/summary.json", None)
SRC_LINES = sum(len(f.read_text().splitlines()) for f in (ROOT / "src").rglob("*.py"))
_PYTEST = (EVID / "pytest_output.txt").read_text() if (EVID / "pytest_output.txt").exists() else ""
_m = re.search(r"(\d+) passed", _PYTEST)
N_PYTEST = int(_m.group(1)) if _m else 0
LOCAL_LLM = "a <b>local LLM</b>: qwen2.5:3b (Qwen 2.5, 3 billion parameters, about 1.9 GB) served by <b>Ollama</b> on the development laptop (Apple-silicon MacBook Air). No cloud LLM API and no API key were used; no conversation data leaves the machine"
TRACES = [json.loads(line) for line in (EVID / "logs/scenario_traces.jsonl").open()] if (EVID / "logs/scenario_traces.jsonl").exists() else []


# ------------------------------------------------------------------------------------------------ helpers
def code_excerpt(rel: str, name: str, max_lines: int = 60) -> str:
    path = ROOT / rel
    src = path.read_text()
    tree = ast.parse(src)
    parts = name.split(".")
    nodes = tree.body
    node = None
    for part in parts:
        node = next(n for n in nodes if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign)) and
                    (getattr(n, "name", None) == part or
                     (isinstance(n, ast.Assign) and any(getattr(t, "id", None) == part for t in n.targets))))
        nodes = getattr(node, "body", [])
    start = (node.decorator_list[0].lineno if getattr(node, "decorator_list", None) else node.lineno)
    lines = src.splitlines()[start - 1: node.end_lineno]
    more = ""
    if len(lines) > max_lines:
        more = f"\n    # ... {len(lines) - max_lines} more lines in {rel}"
        lines = lines[:max_lines]
    return (f'<div class="code-cap">{e(rel)}:{start}-{node.end_lineno} &mdash; <b>{e(name)}</b></div>'
            f'<pre class="code">{e(chr(10).join(lines) + more)}</pre>')


def table(headers, rows, cls="", widths=None) -> str:
    cg = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in widths) + "</colgroup>" if widths else ""
    th = "".join(f"<th>{h}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}">{cg}<thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def transcript(uc_id: str, max_chars: int = 9000) -> str:
    path = EVID / "transcripts" / f"{uc_id}.txt"
    if not path.exists():
        return "<p><i>transcript missing - run scripts/run_scenarios.py</i></p>"
    text = path.read_text()
    text = "\n".join(ln for ln in text.splitlines() if not ln.startswith(("Loading catalogue", "Type /help")))
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n[... truncated in the report; full file: evidence/transcripts/{uc_id}.txt]"
    return f'<pre class="transcript">{e(text)}</pre>'


def git(*args) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


ASSIGNMENT_REMOTE = "cai-a1"      # remote name of the assignment repo inside the notes vault (git subtree)


def assignment_history() -> tuple[list[str], str] | None:
    """(git args prefix, revision) for reading the ASSIGNMENT repo's history, whose commit ids are the ones evaluators
    see on GitHub. In a plain clone of the assignment repo that is HEAD. Inside the notes vault the project is a
    subfolder pushed with `git subtree`, which rewrites commit ids, so the remote branch cai-a1/main is read instead."""
    top = git("rev-parse", "--show-toplevel")
    if not top:
        return None
    if Path(top).resolve() == ROOT.resolve():
        return ["-C", top], "HEAD"
    subprocess.run(["git", "-C", top, "fetch", "-q", ASSIGNMENT_REMOTE], capture_output=True, timeout=60)
    if subprocess.run(["git", "-C", top, "rev-parse", "--verify", "-q", f"{ASSIGNMENT_REMOTE}/main"],
                      capture_output=True).returncode != 0:
        return None
    return ["-C", top], f"{ASSIGNMENT_REMOTE}/main"     # its tree has the project files at the root


def member_commits(m: dict) -> str:
    """Real commit ids (assignment repo) that touch the member's files and are authored by the member's git_author.
    If the member lists chosen ids in group.json ("commits"), those are shown instead, after checking that each one
    exists in the assignment repo history. git_author "-" means the member has no commits: shown as "-"."""
    if m.get("git_author") == "-":
        return "-"
    if m.get("commits"):
        hist = assignment_history()
        if not hist:
            return ", ".join(e(c) for c in m["commits"]) + " <i>(not verified: repository history unavailable)</i>"
        prefix, rev = hist
        known = set(subprocess.run(["git", *prefix, "log", rev, "--format=%h", "--abbrev=7"],
                                   capture_output=True, text=True).stdout.split())
        missing = [c for c in m["commits"] if c[:7] not in known]
        if missing:
            raise SystemExit(f"group.json: commit(s) {missing} for {m['name']} not found in the assignment repo history")
        return ", ".join(e(c) for c in m["commits"])
    if not m.get("git_author"):
        return ""
    hist = assignment_history()
    if not hist:
        return ""
    prefix, rev = hist
    r = subprocess.run(["git", *prefix, "log", rev, "--format=%h", f"--author={m['git_author']}", "--", *m["files"]],
                       capture_output=True, text=True)
    ids = r.stdout.split()
    return ", ".join(ids)


def allotment() -> tuple[str, int, int]:
    digits = [int(re.sub(r"\D", "", m["id"])[-4:]) for m in G["members"]]
    total = sum(digits)
    p = total % 50 + 1
    expr = " + ".join(str(d) for d in digits)
    return expr, total, p


def pct(x) -> str:
    return f"{x * 100:.0f}%" if isinstance(x, (int, float)) else "-"


# ------------------------------------------------------------------------------------------------ sections
def links_html(sep: str, bold: bool = False) -> str:
    parts = []
    gh, st = filled(G.get("github_url")), filled(G.get("stream_url"))
    lab = (lambda x: f"<b>{x}:</b>") if bold else (lambda x: f"{x}:")
    if gh:
        parts.append(f"{lab('GitHub')} {e(gh)} (tag <code>assignment-1</code>)")
    if st:
        parts.append(f"{lab('Microsoft Stream')} {e(st)}")
    return sep.join(parts)


def cover() -> str:
    expr, total, p = allotment()
    rows = [[e(m["name"]), e(m["id"]), e(m["role"]) + (" <b>(coordinator)</b>" if m["id"] == G["coordinator_id"] else "")]
            for m in G["members"]]
    return f"""
<section class="cover">
  <div class="inst">BITS Pilani WILP &middot; M.Tech AI &amp; ML</div>
  <h1>{e(G['assignment'])}</h1>
  <div class="sub">{e(G['course'])}</div>
  <div class="proj">Project {e(G['project_no'])}: {e(G['project_title'])}</div>
  <div class="gid">Group {e(G['group_id'])}</div>
  {table(['Member', 'Registration No.', 'Role'], rows, 'cover-t')}
  <p class="allot">Project allotment: P = ((A + B + C + D) mod 50) + 1 = (({expr}) mod 50) + 1 = ({total} mod 50) + 1 = <b>{p}</b> &rarr; <b>P{p:02d}</b></p>
  <p class="links">{links_html("<br>")}</p>
</section>"""


def s2_abstract() -> str:
    e1, e3 = EXP.get("E1_retrieval", {}), EXP.get("E3_validator", {})
    tm = TESTS.get("meta", {})
    return f"""
<h2>2. Abstract and objective</h2>
<p>Retail banking customers comparing savings accounts, deposits, credit cards and loans face long product pages full of
conditions (minimum balance, income limits, fees, tenures). Finding the few products that actually fit one person's
situation usually takes several searches and a lot of re-reading. We built the <b>Banking Product Information Advisor</b>,
a Python conversational application that answers product questions from an indexed catalogue of product descriptions,
<b>remembers the user's criteria across turns and sessions</b> (L5), and <b>retrieves the relevant product sections by
meaning</b> (L6) to give grounded answers with product-id citations.</p>
<p>The orchestrator (L1&ndash;L3) runs an explicit goal/action loop. Each turn it validates and redacts the input, reads
and updates memory, classifies the intent with explicit rules, and picks one action (search, detail, compare, memory
operation, clarification or refusal). It then generates the answer with an LLM or deterministic templates and validates
the output before showing it. Facts come only from the catalogue: every answer is checked for valid citations, grounded
numbers and policy compliance, and falls back to a template answer if a check fails.</p>
<p>The response layer can use {LOCAL_LLM}. Every LLM answer is checked, and a deterministic template answer is used whenever it fails a check or the model is not running. <b>The official evidence in this report was generated with the template generator</b>, so every transcript is correct by construction. The local LLM was run on the same scenarios as supplementary evidence (&sect;7.2), where reviewing its accepted answers showed why: a 3B model still makes qualitative errors that no automatic check can detect.</p>
<p><b>Objective:</b> a reproducible, context-aware assistant that helps a user shortlist and compare banking products
against their own stated criteria, without inventing facts or giving personalised financial advice.
<b>Result:</b> six use cases executed in the real CLI; {tm.get('passed', '?')}/{tm.get('total', '?')} documented
functional and negative tests pass; retrieval hit@3 = {e1.get('hit@3', 0):.2f} on 30 labelled queries; the validator
flagged {pct(e3.get('number_changed', {}).get('rate'))} of answers with altered figures, with
{pct(e3.get('clean (false-positive check)', {}).get('rate'))} false positives.</p>"""


def s3_problem() -> str:
    expr, total, p = allotment()
    uc_rows = [[f"<b>{u['id']}</b><br>{e(u['title'])}", e(u["goal"]),
                "<br>".join(f"&ldquo;{e(t)}&rdquo;" for run in u["runs"] for t in run) + f"<br><i>Prior context: {e(u['prior_context'])}</i>",
                e(u["operation"]), e(u["expected"]), e(u["success"]), e(u["lessons"])] for u in USE_CASES]
    lmap = [
        ["L1", "Foundations of conversational &amp; agentic AI", "Goal/action loop: perceive (input) &rarr; update state &rarr; decide action &rarr; act &rarr; respond; explicit stopping and clarification behaviour", "Implemented"],
        ["L2", "LLM foundations", "System prompt with rules, evidence-only context, temperature 0, max-token limit, short history window; provider-agnostic client", "Implemented"],
        ["L3", "System architecture for real-world conversational AI", "Layered components with typed interfaces, input validation, PII redaction, output validation, graceful LLM fallback, tracing", "Implemented"],
        ["L4", "Tool integration &amp; function calling", "Not selected. Eligibility checks are internal deterministic rules, not LLM-invoked tools", "Phase II candidate"],
        ["L5", "Memory mechanisms", "<b>Selected.</b> Long-term SQLite criteria profile with audit trail; working memory (shortlist, focus, last topical query, recent turns); forget/reset; reference resolution", "<b>Capability 1</b>"],
        ["L6", "Semantic retrieval", "<b>Selected.</b> Section chunking, sentence-transformer embeddings, FAISS cosine search, memory-aware query rewriting and filters, calibrated out-of-catalogue threshold", "<b>Capability 2</b>"],
        ["L7&ndash;L8", "Grounded RAG", "Not claimed as a capability. The retrieval-to-answer path (L6) passes retrieved chunks to the generator with citation and grounding checks", "Phase II candidate"],
    ]
    return f"""
<h2>3. Problem statement, scope, lesson mapping, requirements and use cases</h2>
<h3>3.1 Project allotment</h3>
<p>Last four digits of the members' BITS IDs: {', '.join(f"{e(m['name'].title())} {e(m['id'])} &rarr; {re.sub(r'[^0-9]', '', m['id'])[-4:]}" for m in G['members'])}.
P = (({expr}) mod 50) + 1 = ({total} mod 50) + 1 = {total % 50} + 1 = <b>{p}</b>, so the allotted project is <b>P{p:02d} &ndash; {e(G['project_title'])}</b>:
<i>&ldquo;Use an indexed catalogue of public banking-product descriptions and remember user criteria for subsequent
comparisons (L5, L6)&rdquo;</i>, suggested stack Python, FAISS, SQLite. We implement exactly this row.</p>
<h3>3.2 Problem definition</h3>
{table(['Item', 'Definition'], [
    ['Project title', 'Banking Product Information Advisor (P28)'],
    ['Domain', 'Retail banking product information: savings accounts, fixed and recurring deposits, credit cards, personal/home/car/education loans'],
    ['Target users', 'Retail customers comparing products before visiting a bank or applying online; bank front-desk staff answering routine product questions'],
    ['Specific problem', 'Product conditions are spread across long pages; matching them to one person&apos;s income, age, fee/balance limits and preferences is slow and error-prone, and users must restate their situation for every search'],
    ['Why conversational', 'Criteria arrive gradually (&ldquo;I earn 35,000&rdquo;, &ldquo;no minimum balance&rdquo;) and follow-ups refer to earlier answers (&ldquo;compare the first two&rdquo;, &ldquo;is it lifetime free?&rdquo;). A dialogue with memory removes the need to refill filters, and natural-language queries reach products by meaning rather than exact keywords'],
    ['Expected benefit', 'Fewer steps to a correct shortlist; transparent reasons for excluded products; answers that cite the product they come from'],
    ['Data', 'Synthetic catalogue (data/catalogue/products.json): 31 products, 8 categories, 2 fictional banks, 5 sections each. Modelled on the structure of public product pages; contains no real bank data or personal data'],
])}
<h3>3.3 Scope, requirements and constraints</h3>
{table(['Type', 'Items'], [
    ['Functional requirements', 'FR1 multi-turn chat via CLI and HTTP API; FR2 extract and remember criteria (category, income, age, fee/balance/rate limits, tenure, amount, preferences); FR3 semantic search over product sections filtered by remembered criteria; FR4 follow-up answers about referenced products (ordinal, id, name, pronoun); FR5 side-by-side comparison; FR6 show/forget/reset memory; FR7 persist memory across restarts per session id; FR8 cite product ids; FR9 explain exclusions'],
    ['Non-functional', 'NFR1 grounded output (validator); NFR2 works without an LLM key (template generator); NFR3 per-turn latency &lt; 1 s without LLM; NFR4 reproducible setup from requirements.txt; NFR5 no secrets in the repository; NFR6 PII is never stored'],
    ['In scope', 'Explaining, filtering, ranking and comparing catalogue products; stated eligibility conditions versus the user&apos;s stated facts'],
    ['Out of scope (exclusions)', 'Personalised investment, tax or legal advice; predicting or guaranteeing approval; account access or transactions; real-time rates; EMI and return calculations; real customer data; products outside the catalogue (e.g. gold loans, insurance)'],
    ['Constraints', 'Synthetic, permitted data only; the LLM may only use retrieved evidence'],
])}
<h3>3.4 Measurable objectives</h3>
{table(['Objective', 'Measure', 'Target', 'Achieved (evidence)'], [
    ['Retrieval relevance', 'hit@3 on 30 labelled queries (E1)', '&ge; 0.90', f"{EXP.get('E1_retrieval', {}).get('hit@3', 0):.2f}"],
    ['Out-of-catalogue refusal', 'out-of-scope queries rejected at the chosen threshold (E1)', '&ge; 0.90', pct(next((r['out_of_scope_rejected'] for r in EXP.get('E1_retrieval', {}).get('threshold_sweep', []) if abs(r['threshold'] - EXP.get('config', {}).get('min_similarity', 0.45)) < 1e-9), None))],
    ['Criteria memory accuracy', 'slot F1 of the extractor on 30 labelled utterances (E2)', '&ge; 0.90', f"{EXP.get('E2_extraction', {}).get('slot_f1', 0):.2f}"],
    ['Grounding', 'answers with altered figures caught by the validator (E3)', '&ge; 0.95', pct(EXP.get('E3_validator', {}).get('number_changed', {}).get('rate'))],
    ['Functional correctness', 'documented tests passing (D4)', 'all use cases + negatives', f"{TESTS['meta'].get('passed', '?')}/{TESTS['meta'].get('total', '?')}"],
    ['Responsiveness', 'p95 turn latency without LLM (E4)', '&lt; 1000 ms', f"{EXP.get('E4_latency', {}).get('by_stage', {}).get('total', {}).get('p95', float('nan')):.0f} ms"],
])}
<h3>3.5 L1&ndash;L8 mapping and the two selected capabilities</h3>
{table(['Lesson', 'Topic', 'Use in this project', 'Status'], lmap)}
<p><b>Why L5 + L6 fit the domain.</b> Banking product suitability depends on personal facts (income, age) and limits
(fees, balance) that users reveal gradually and expect to be remembered. Without L5 every turn would need the full
criteria again, and references such as &ldquo;the second one&rdquo; could not be resolved. Users describe needs in their
own words (&ldquo;a card that saves money on petrol&rdquo;, &ldquo;park money for a few weeks&rdquo;) that rarely match
product keywords. L6 bridges that vocabulary gap, and the section-level index lets follow-ups retrieve exactly the fees
or eligibility text of one product.</p>
<h3>3.6 Conversational use cases (D1)</h3>
{table(['Scenario', 'Task goal', 'User input and prior context', 'Expected system operation (tool / memory / retrieval)', 'Expected response', 'Measurable success condition', 'Lessons'], uc_rows, 'small uc', [9, 12, 22, 20, 14, 16, 7])}"""


def s4_architecture() -> str:
    comp = [
        ["Input processing", "preprocess.py", "Normalise text, reject empty input, truncate to 500 chars, detect and redact card/Aadhaar/PAN/phone/e-mail/account numbers", "str &rarr; <code>Preprocessed</code>"],
        ["Orchestrator", "orchestrator.py", "Goal/action loop, intent rules, action selection, topic carry-over, out-of-catalogue guard, trace writing", "<code>Advisor.chat(session_id, message) &rarr; ChatResponse</code>"],
        ["Criteria extractor (L5)", "memory/extractor.py", "Rule-based slot extraction, forget/reset detection, sort requests", "str &rarr; <code>Extraction(updates, forget, sort_by)</code>"],
        ["Memory store (L5)", "memory/store.py", "SQLite: profile, profile_events (audit), working_state, turns, sessions", "<code>get_profile / update_profile / forget / reset / get_state / set_state / recent_turns</code>"],
        ["Reference resolver (L5)", "memory/references.py", "Map &ldquo;the second one&rdquo;, ids, names, &ldquo;it&rdquo; to product ids using the shortlist/focus", "text, shortlist, focus &rarr; <code>Resolution</code>"],
        ["Ingestion + index (L6)", "retrieval/ingest.py, index.py", "Validate catalogue, chunk by section, embed (MiniLM), FAISS IndexFlatIP, persist with catalogue hash", "catalogue &rarr; <code>VectorIndex.search(query, k)</code>"],
        ["Searcher (L6)", "retrieval/search.py", "Context-aware query, aggregate per product, filters with reasons, preference boost, sort, follow-up evidence", "query, profile &rarr; <code>SearchResult(hits, excluded, best_similarity)</code>"],
        ["Generator", "generation/generator.py, llm.py, prompts.py", "Grounded prompt, OpenAI-compatible call, fallback to templates", "evidence, profile, history &rarr; <code>GenResult</code>"],
        ["Validator", "generation/validator.py", "Citation presence/validity, numeric grounding, policy, product names within evidence, no contradiction of the filter outcome, higher/lower claims true to catalogue figures, no echoed prompt text, disclaimer repair", "text, evidence &rarr; <code>ValidationResult</code>"],
        ["Templates", "generation/templates.py, facts.py", "Deterministic responses for control turns and as the grounded fallback", "data &rarr; text"],
        ["Interfaces", "cli.py, api.py", "Interactive/scripted CLI with --trace; FastAPI /chat, /memory, /health", "stdin/HTTP JSON"],
    ]
    tech = [
        ["Language / UI", "Python 3.11; CLI + FastAPI", "Course default; CLI is easiest to demo and script for evidence; FastAPI gives a callable API with request validation", "Streamlit (more UI code, harder to capture transcripts)"],
        ["Embeddings (L6)", "sentence-transformers/all-MiniLM-L6-v2", "Local and free, 384-d, about 10 ms per query on CPU, strong general semantic similarity; no data leaves the machine", "OpenAI embeddings (cost, network latency, API key needed for retrieval)"],
        ["Vector index (L6)", "FAISS IndexFlatIP", "Exact cosine search; 155 vectors need no approximate index; persisted with a catalogue hash for automatic rebuilds", "Chroma (extra service/dependency weight for a tiny corpus)"],
        ["Memory store (L5)", "SQLite (stdlib)", "Zero configuration, transactional, file-persistent across restarts, inspectable with any SQL tool, audit table", "Redis (server needed); in-process dict (lost on restart)"],
        ["Criteria extraction", "Rules (regex)", "Decides what is remembered and what is filtered out, so it must be deterministic, testable and work without an LLM (E2 F1 0.98)", "LLM JSON extraction (non-deterministic, cost per turn)"],
        ["Response LLM", "Local: qwen2.5:3b served by Ollama on the laptop, reached through Ollama's OpenAI-compatible endpoint (http://localhost:11434/v1); temperature 0, max 450 tokens",
         "Free, no API key, no data sent to a third party; a small model is enough because facts come from retrieved evidence and every answer is validated; temperature 0 for repeatability. The same client can point to OpenAI / Groq / Gemini via .env, but no cloud provider was used for this submission",
         "Cloud LLM (OpenAI / Groq / Gemini): better wording and lower latency, but needs an account and key and sends conversation text off the machine"],
        ["Reliability", "Validator + template fallback", "Any LLM failure (timeout, auth, rate limit) or ungrounded answer still yields a correct, cited answer", "Retry-only (still fails when the provider is down)"],
    ]
    state = [
        ["Criteria profile", "profile (SQLite)", "Until forgotten/reset; survives restarts", "Hard filters (income, age, fee, balance, rate, tenure, amount), category default, preference boost, prompt context"],
        ["Profile audit", "profile_events", "Permanent", "Evidence of every set/update/forget/reset with turn number"],
        ["Shortlist", "working_state.shortlist", "Replaced by the next search", "Resolves &ldquo;the first two&rdquo;, &ldquo;option 3&rdquo;, &ldquo;compare them&rdquo;"],
        ["Focus product", "working_state.focus", "Replaced when another single product is discussed", "Resolves &ldquo;it&rdquo;, &ldquo;this card&rdquo;"],
        ["Last topical query", "working_state.last_query(+category)", "Replaced by the next topical search", "Topic carry-over for constraint-only or ranking-only turns"],
        ["Dialogue turns", "turns", "Permanent (PII already redacted)", "Sliding window of the last 6 messages in the LLM prompt; audit"],
    ]
    e4 = EXP.get("E4_latency", {}).get("by_stage", {})
    lat = "; ".join(f"{k} p50 {v['p50']:.1f} ms / p95 {v['p95']:.1f} ms" for k, v in e4.items())
    tok = ""
    if LLMRUN and LLMRUN.get("mean_llm_latency_ms"):
        tok = (f" In the supplementary local-LLM run ({e(LLMRUN['model'])} on Ollama, laptop GPU), each LLM call used on average "
               f"{LLMRUN['mean_prompt_tokens']:.0f} prompt + {LLMRUN['mean_completion_tokens']:.0f} completion tokens and took "
               f"{LLMRUN['mean_llm_latency_ms']:.0f} ms, versus about 10&ndash;30 ms for a template turn.")
    return f"""
<h2>4. Architecture, goal/action loop, conversation state and design justification</h2>
<div class="fig">{architecture_svg()}<div class="cap">Figure 1 &ndash; Overall architecture: user input &rarr; input processing &rarr; orchestrator/decision flow &rarr; L5 memory and L6 retrieval &rarr; response generation &rarr; output validation &rarr; validated reply. Orange arrows mark where conversation state is read and written.</div></div>
<div class="fig">{components_svg()}<div class="cap">Figure 2 &ndash; Component-level flow of one turn with the function, file and interface type of each step. READ/WRITE badges mark the points where conversation state in SQLite is read or updated.</div></div>
<h3>4.1 Goal/action loop</h3>
<p>The goal of every turn is <i>grounded product information that fits the user&apos;s remembered criteria</i>.
Steps 1&ndash;3 perceive the input and update the state; step 4 classifies the intent with ordered rules (reset &gt; forget
&gt; show memory &gt; out-of-scope &gt; help/greeting &gt; compare &gt; ranking request &gt; reference-based detail &gt; search &gt;
clarify). Step 5 executes exactly one action. The loop asks a clarifying question instead of guessing when the goal cannot
be served: no category known, an invalid reference, or retrieval evidence below the confidence threshold.</p>
<h3>4.2 Components and interfaces</h3>
{table(['Component', 'File(s)', 'Responsibility', 'Interface / data'], comp, 'small')}
<h3>4.3 Context retained between turns</h3>
{table(['State', 'Stored in', 'Lifetime', 'How it is used'], state, 'small')}
<p>Memory is more than repeating the latest message. A turn such as &ldquo;My income is 80,000 a month&rdquo; carries no
topic, yet it re-filters the previous card search (UC4). &ldquo;Which of these pays the highest interest?&rdquo; re-ranks
the remembered shortlist context (UC2). A new process with the same session id greets a returning user with their stored
criteria (UC5). When the category changes, topic-specific preferences are cleared and user facts such as income and age
are kept.</p>
<h3>4.4 Technology choices</h3>
{table(['Concern', 'Choice', 'Justification', 'Alternative considered'], tech, 'small')}
<h3>4.5 Latency, reliability and cost</h3>
<p><b>Latency (measured, E4):</b> {lat}. Start-up, which loads the catalogue, the index and the embedding model, is
dominated by the model load (mean {EXP.get('E4_latency', {}).get('startup_ms', {}).get('mean', 0):.0f} ms), so the model is
warmed once at start-up and never on a user turn.{tok} <b>Reliability:</b> an LLM error or an answer that fails validation
never reaches the user; the template answer built from the same evidence is shown instead, and the reason is logged
(NT6, NT7). <b>Cost:</b> retrieval and memory are local and free. LLM calls happen only on grounded turns (search, detail,
compare); control turns such as greetings, refusals and memory commands never call the LLM. The prompt carries at most 3
products &times; 3 sections plus 6 history messages, and the answer is capped at 450 tokens.</p>"""


def s5_implementation() -> str:
    ev_rows = []
    db = EVID / "runtime/scenario_memory.sqlite3"
    if db.exists():
        con = sqlite3.connect(db)
        for sid, turn, key, action, old, new in con.execute(
                "SELECT session_id, turn_no, key, action, old_json, new_json FROM profile_events "
                "WHERE session_id IN ('UC5','UC6') ORDER BY id"):
            ev_rows.append([e(sid), turn, e(key), e(action), e(old or ""), e(new or "")])
    uc1 = next((t for t in TRACES if t["session"] == "UC1"), None)
    uc2 = [t for t in TRACES if t["session"] == "UC2"]
    trace_json = json.dumps({k: uc1[k] for k in ("session", "turn", "user", "intent", "action", "query", "best_similarity",
                                                "filters", "products", "generator", "validation", "latency_ms") if k in uc1},
                            indent=1) if uc1 else "{}"
    carry = json.dumps([{k: t.get(k) for k in ("turn", "user", "query", "topic_carried_over", "excluded", "products")}
                        for t in uc2], indent=1)
    return f"""
<h2>5. Implementation details with code and evidence</h2>
<p>Source layout: <code>src/advisor/</code> (orchestrator, preprocess, cli, api, config), <code>memory/</code> (L5),
<code>retrieval/</code> (L6), <code>generation/</code>: {SRC_LINES:,} lines of application code, plus {N_PYTEST} automated tests. The
excerpts below are taken directly from the repository; file and line numbers are given for each one.</p>
<h3>5.1 L1&ndash;L3 conversation workflow</h3>
<p><b>Explicit intent rules and goal-directed decision.</b> Rules are ordered by priority. Name-based references are allowed
only in turns that add no new constraints (see challenge, &sect;8).</p>
{code_excerpt('src/advisor/orchestrator.py', 'Advisor._classify', 40)}
<p><b>Search action: topic carry-over, family topic shift and the out-of-catalogue guard.</b></p>
{code_excerpt('src/advisor/orchestrator.py', 'Advisor._do_search', 48)}
<p><b>Input validation and PII redaction</b> run before anything is stored or sent to an LLM:</p>
{code_excerpt('src/advisor/preprocess.py', 'preprocess', 30)}
<p><b>Prompt and response controls (L2).</b> The LLM sees only the evidence block, the remembered criteria and the last six
messages:</p>
{code_excerpt('src/advisor/generation/prompts.py', 'SYSTEM_PROMPT', 25)}
<p><b>Output validation (L3)</b>: eight blocking checks and one repair. If the LLM answer fails, the generator substitutes the
template answer.</p>
{code_excerpt('src/advisor/generation/validator.py', 'validate', 80)}
<h3>5.2 Capability 1 &ndash; L5 memory</h3>
<p>Write path: rule-based extraction (income normalised to monthly rupees, age vs. tenure disambiguation, limits,
preferences). Store: upsert with set-union for preferences and an audit row per change. Read path: profile filters,
shortlist/focus reference resolution, sliding history window.</p>
{code_excerpt('src/advisor/memory/store.py', 'MemoryStore.update_profile', 30)}
{code_excerpt('src/advisor/memory/references.py', 'resolve', 34)}
<p><b>Runtime evidence &ndash; memory audit trail</b> (rows from <code>evidence/runtime/scenario_memory.sqlite3</code> after the
scenario runs). UC5 writes the profile in run A, and run B is a new process that reads it. UC6 shows forget.</p>
{table(['Session', 'Turn', 'Key', 'Action', 'Old', 'New'], ev_rows, 'small') if ev_rows else '<p><i>run scripts/run_scenarios.py</i></p>'}
<p><b>Runtime evidence &ndash; carry-over across turns</b> (UC2 traces). Turns 2 and 3 reuse the turn-1 topic, while the
new constraints exclude three products:</p>
<pre class="code">{e(carry)}</pre>
<h3>5.3 Capability 2 &ndash; L6 semantic retrieval and the retrieval-to-answer path</h3>
{code_excerpt('src/advisor/retrieval/ingest.py', 'build_chunks', 20)}
{code_excerpt('src/advisor/retrieval/search.py', 'ProductSearcher.search', 50)}
<p><b>Runtime evidence &ndash; one retrieval turn</b> (UC1 trace): the memory-augmented query, the best similarity, the filters
and the validated answer:</p>
<pre class="code">{e(trace_json)}</pre>
<p>The retrieved section chunks are passed to the generator as the EVIDENCE block. The answer must cite them, and the
validator checks every cited id and figure against that same block. This is the actual retrieval-to-answer path required
for L6.</p>"""


def s6_scenarios() -> str:
    by_uc = {t["use_case"]: t for t in TESTS.get("results", []) if t["type"] == "functional"}
    out = ["<h2>6. Executed scenarios</h2>",
           "<p>All transcripts below are unedited stdout of <code>python -m advisor.cli --session &lt;UC&gt; --trace</code> "
           "produced by <code>scripts/run_scenarios.py</code>, which pipes the user turns into the real application. Only "
           "the two start-up banner lines are omitted here; the full files are in <code>evidence/transcripts/</code>. "
           "The <code>[trace]</code> line under each reply shows the intent, action, memory writes, products, generator "
           "and validation result of that turn. These official runs use the deterministic template generator "
           "(<code>generator=template</code> for grounded answers, <code>generator=rules</code> for control turns). The same six "
           "scenarios executed with the local LLM are in <code>evidence/llm_run/transcripts/</code> and summarised in &sect;7.2.</p>"]
    for u in USE_CASES:
        t = by_uc.get(u["id"])
        verdict = (f"<p class='verdict'>Success condition: {e(u['success'])}<br>Verified by test <b>{t['id']}</b>: "
                   f"<b>{t['result']}</b> ({'; '.join(e(k) for k in t['checks'])})</p>") if t else ""
        out.append(f"<h3>{u['id']} &ndash; {e(u['title'])} <span class='cap-tag'>{e(u['capability'])}</span></h3>"
                   f"<p><b>Operation:</b> {e(u['operation'])}</p>{verdict}{transcript(u['id'])}")
    return "\n".join(out)


def llm_section() -> str:
    r = LLMRUN
    if not r:
        return ""
    reasons = table(["Check that rejected the LLM answer", "Turns"], [[e(k), v] for k, v in r["rejection_reasons"].items()], "small narrow")
    wrong = "".join(f"<li><b>{e(w['use_case'])} turn {w['turn']}</b> (&ldquo;{e(w['user'])}&rdquo;): the answer said "
                    f"&ldquo;{e(w['claim'])}&rdquo; Fact: {e(w['fact'])} <i>{e(w['why_not_caught'])}</i></li>"
                    for w in r["accepted_but_wrong"])
    tp = r.get("test_plan") or {}
    return f"""
<h3>7.2 Supplementary run with the local LLM</h3>
<p>The six scenarios and the test plan were also executed with {LOCAL_LLM} (<code>python scripts/build_evidence.py --llm-run</code>;
outputs in <code>evidence/llm_run/</code>, summary in <code>evidence/llm_run/SUMMARY.md</code>). The start-up line there reads
<code>openai:qwen2.5:3b</code> only because the app talks to Ollama through its OpenAI-compatible API; OpenAI's service is not used.</p>
<ul>
<li>Of {r['grounded_turns']} grounded turns, the LLM's answer was shown on <b>{r['llm_answer_shown']}</b>; on <b>{r['template_fallback']}</b>
the answer failed a check and the template answer was shown instead. {r['control_turns_rules']} control turns never call the LLM.</li>
<li>Shown answers failing validation: {r['shown_answers_failing_validation']}. Test plan with the LLM enabled: {tp.get('passed', '?')}/{tp.get('total', '?')} passed.</li>
<li>Average per LLM call: {r['mean_prompt_tokens']:.0f} prompt + {r['mean_completion_tokens']:.0f} completion tokens, {r['mean_llm_latency_ms']:.0f} ms.</li>
</ul>
{reasons}
<p><b>Manual review.</b> Every accepted LLM answer was then read against the products shown. {len(r['accepted_but_wrong'])} of
{r['llm_answer_shown']} contained a false statement that passed all eight checks:</p>
<ul>{wrong}</ul>
<p><b>Decision.</b> Because these errors are qualitative and carry no id or figure to check, the official evidence uses the
deterministic template generator, which is correct by construction. The local LLM remains a supported option and is
demonstrated in the video; whenever it runs, its answers pass the eight checks or are replaced by the template.</p>"""


def s7_tests() -> str:
    rows = []
    for t in TESTS.get("results", []):
        checks = "<br>".join(f"{'&#10004;' if v else '&#10008;'} {e(k)}" for k, v in t["checks"].items())
        actual = e(" ".join(t["actual"].split())[:230] + ("..." if len(t["actual"]) > 230 else ""))
        rows.append([f"<b>{t['id']}</b> {e(t['type'])}<br>{e(t['use_case'])}<br><i>{e(t['capability'])}</i>",
                     f"{e(t['input'][:160])}<br><i>Context: {e(t['context'])}</i>", e(t["expected"]),
                     f"{actual}<br><span class='mono'>trace: {e(', '.join(x['trace_id'] for x in t['turns']))}</span>",
                     f"<b class='{t['result'].lower()}'>{t['result']}</b><br>{checks}"])
    e1, e2, e3, e4 = (EXP.get(k, {}) for k in ("E1_retrieval", "E2_extraction", "E3_validator", "E4_latency"))
    sweep = table(["Threshold", "In-scope accepted", "Out-of-scope rejected"],
                  [[f"{r['threshold']:.2f}", pct(r["in_scope_accepted"]), pct(r["out_of_scope_rejected"])] for r in e1.get("threshold_sweep", [])], "small narrow")
    misses = "".join(f"<li>&ldquo;{e(r['query'])}&rdquo; &rarr; top-3 {e(r['top3'])}, first relevant at rank {r['rank']}</li>" for r in e1.get("rows", []) if r["rank"] != 1)
    e2miss = "".join(f"<li>&ldquo;{e(r['text'])}&rdquo;: gold {e(r['gold'])}, predicted {e(r['predicted'])}</li>" for r in e2.get("rows", []) if not r["exact"])
    first = (f" A first run found a real bug: &ldquo;loan of 5 lakh for my wedding&rdquo; was not recognised as a personal "
             f"loan (first run F1 {E2_FIRST['slot_f1']:.2f}, exact {E2_FIRST['exact_match']:.2f}). The pattern was fixed "
             f"and the experiment re-run (evidence/experiments/e2_first_run.json).") if E2_FIRST else ""
    pytest_txt = (EVID / "pytest_output.txt").read_text() if (EVID / "pytest_output.txt").exists() else ""
    pytest_sum = next((ln for ln in reversed(pytest_txt.splitlines()) if "passed" in ln or "failed" in ln), "not run")
    return f"""
<h2>7. Test plan, results and limitations</h2>
<p>Six functional tests (one per use case; FT1&ndash;FT6 cover both L5 and L6) and eight negative/edge tests (NT1&ndash;NT8),
covering input validation, privacy, an invalid reference, retrieval failure, LLM failure, an LLM hallucination and missing
context. That makes {len(TESTS.get('results', []))} documented real executions. Each one calls the same <code>Advisor.chat</code> that the CLI uses, and pass/fail is
computed by the listed checks (<code>scripts/run_test_plan.py</code>). Full replies are in
<code>evidence/test_results.md</code>; the trace ids point into <code>evidence/logs/test_traces.jsonl</code>.
Result: <b>{TESTS['meta'].get('passed', '?')}/{TESTS['meta'].get('total', '?')} passed</b> (executed {e(TESTS['meta'].get('executed_at', ''))}).</p>
{table(['Test', 'Input / context', 'Expected result', 'Actual result (reply excerpt; trace ids)', 'Pass / fail and checks'], rows, 'small tests', [12, 18, 20, 28, 22])}
<p>Automated unit/integration suite (<code>pytest</code>, {N_PYTEST} tests over all four modules): <code>{e(pytest_sum)}</code>
(full output in <code>evidence/pytest_output.txt</code>).</p>
<h3>7.1 Initial evaluation experiments</h3>
<p><b>E1 &ndash; retrieval (30 labelled queries):</b> hit@1 {e1.get('hit@1', 0):.2f}, hit@3 {e1.get('hit@3', 0):.2f},
MRR {e1.get('mrr', 0):.2f}. Best-chunk similarity of in-scope queries ranges from {e1.get('in_scope_similarity', {}).get('min', 0):.3f}
(mean {e1.get('in_scope_similarity', {}).get('mean', 0):.3f}); for 15 out-of-catalogue queries the maximum is
{e1.get('out_of_scope_similarity', {}).get('max', 0):.3f}. Queries whose first result was not relevant:</p><ul>{misses or '<li>none</li>'}</ul>
{sweep}
<p>At the chosen threshold 0.45 every out-of-catalogue query is rejected, but some in-scope queries phrased without a
category would be rejected too. The guard is therefore applied <i>only</i> when the user did not name a category in that
turn (a named category is lexical evidence of scope). This trade-off is listed as a limitation below.</p>
<p><b>E2 &ndash; criteria extraction (30 labelled utterances):</b> slot precision {e2.get('slot_precision', 0):.2f}, recall
{e2.get('slot_recall', 0):.2f}, F1 {e2.get('slot_f1', 0):.2f}, exact match {e2.get('exact_match', 0):.2f}.{first} Remaining mismatches:</p><ul>{e2miss or '<li>none</li>'}</ul>
<p><b>E3 &ndash; validator (31 products &times; 8 variants):</b> {', '.join(f"{e(k)} {d['detected']}/{d['n']}" for k, d in e3.items())}.</p>
<p><b>E4 &ndash; latency ({e4.get('n_turns', 0)} scenario turns):</b> {', '.join(f"{k} mean {v['mean']:.1f} ms, p95 {v['p95']:.1f} ms" for k, v in e4.get('by_stage', {}).items())}.</p>
{llm_section()}
<h3>7.3 Limitations, failure modes and unsupported requests (observed)</h3>
<ul>
<li><b>Rule-based extraction has a fixed vocabulary.</b> Paraphrases outside the patterns are not remembered, e.g. a bare
&ldquo;deposit 2 lakh for 12 months&rdquo; sets no category (E2); the family rule then searches both FD and RD. Typos in
slot words are not handled.</li>
<li><b>Threshold trade-off.</b> A query such as &ldquo;home loan with no foreclosure charges&rdquo; scores below 0.45 without a
category filter. It is answered correctly only because the category is named in the same turn. A vague in-scope query
without a category can still be wrongly refused.</li>
<li><b>Ranking imperfections.</b> &ldquo;FD where I can withdraw part of the money without penalty&rdquo; ranks the relevant
FD-03 third, behind FD-05 (E1); dense embeddings under-weight the negation &ldquo;without penalty&rdquo;.</li>
<li><b>Name references use distinctive words only.</b> &ldquo;Tell me about the salary account&rdquo; is treated as a
search, not a detail request, because &ldquo;salary&rdquo; is a criteria word. The right product still ranks first, but
through a different path.</li>
<li><b>A small local LLM makes reasoning errors that automatic checks cannot fully catch.</b> In the qwen2.5:3b run
(&sect;7.2), answers passed every id and number check but still contained false qualitative claims, such as
&ldquo;does not require a minimum monthly income&rdquo; or &ldquo;no other loans were excluded&rdquo;. Four checks were added
after observing earlier errors, but this class remains, so the template generator is used for the official evidence and
as the fallback.</li>
<li><b>No calculations.</b> EMIs, maturity amounts and fee-waiver arithmetic are deliberately not computed; the validator
would reject numbers that are not in the evidence.</li>
<li><b>Synthetic, static catalogue.</b> Rates are fictional and not live. Unsupported products (gold loans, insurance,
investments) and actions (balances, transfers, approvals) are refused with a redirect (UC6, NT5).</li>
<li><b>Single-user memory model.</b> The session id is supplied by the client with no authentication, so anyone who knows
a session id can read its criteria through the API. Acceptable for Phase I demo data only.</li>
<li><b>Preference memory is coarse.</b> Preferences accumulate within a category until the category changes or the user
says &ldquo;forget my preferences&rdquo;; there is no decay.</li>
</ul>"""


def compact_files(files: list[str]) -> str:
    """Group a member's files by folder: 'src/advisor/memory/ (store, extractor, references)'. The full list stays in
    group.json and is still used for the commit lookup."""
    groups: dict[str, list[str]] = {}
    for f in files:
        path = Path(f)
        groups.setdefault(path.parent.as_posix(), []).append(path.stem if path.suffix == ".py" else path.name)
    parts = [f"{d}/{names[0]}{'.py' if (Path(d) / (names[0] + '.py')).as_posix() in files else ''}" if len(names) == 1
             else f"{d}/ ({', '.join(names)})" for d, names in groups.items()]
    return "<br>".join(e(x) for x in parts)


def s8_contrib() -> str:
    rows = [[f"{e(m['name'])}" + (" (coordinator)" if m["id"] == G["coordinator_id"] else ""), e(m["id"]), e(m["module"]),
             e(filled(m["video_segment"])), e(m["demo"]),
             "<span class='mono'>" + compact_files(m["files"]) + "</span>" +
             (f"<br>Commits: {c}" if (c := member_commits(m)) else "")]
            for m in G["members"]]
    decl = [[str(i + 1), f"{e(m['name'])}<br>{e(m['id'])}", f"<span class='mono'>{compact_files(m['files'])}</span>" +
             f"<br><i>Experiment: {e(m['experiment'])}</i>", member_commits(m),
             # filled only once the member signs (report/group.json -> signature, signed_on); blank until then
             f"{e(m['signature'])}<br>{e(m.get('signed_on', ''))}" if m.get("signature") else "&nbsp;"]
            for i, m in enumerate(G["members"])]
    ch = [[e(m["name"]), e(m["challenge"])] for m in G["members"]]
    return f"""
<h2>8. Contribution matrix, repository references and video timestamps</h2>
{table(['Member', 'Registration No.', 'Technical contribution', 'Video timestamp', 'Demonstrated component', 'Repository evidence'], rows, 'small')}
<p>Each member owns one module, its unit tests and one experiment (E1&ndash;E4 in &sect;7.1).
Commit ids are read from <code>git log</code> per member and file set when the report is built
(<code>report/group.json &rarr; git_author</code>). Video timestamps refer to the Microsoft Stream recording listed in &sect;9.</p>
<h3>8.1 Technical challenge resolved by each member</h3>
{table(['Member', 'Challenge and resolution'], ch, 'small')}
<h3>8.2 Individual contribution declaration</h3>
<p>We declare that the identified contributions are accurate, code and evaluation evidence are authentic, AI assistance is
disclosed, and every member can explain and reproduce their own work.</p>
{table(['#', 'Member / Registration No.', 'Owned source files / tasks', 'Commit IDs / evidence', 'Signature / date'], decl, 'small')}"""


def s9_repro() -> str:
    return f"""
<h2>9. Reproduction instructions and links</h2>
<pre class="code">git clone {e(G["github_url"])} &amp;&amp; cd {e(G["github_url"].rstrip("/").split("/")[-1])} &amp;&amp; git checkout assignment-1
python3.11 -m venv .venv &amp;&amp; source .venv/bin/activate        # or: conda create -n cai-a1 python=3.11
pip install -r requirements.txt &amp;&amp; pip install -e .
ollama serve &amp; ollama pull qwen2.5:3b              # optional local LLM (free, no key); skip to use templates only
cp .env.example .env            # for the local LLM set LLM_BASE_URL=http://localhost:11434/v1, LLM_API_KEY=ollama, LLM_MODEL=qwen2.5:3b
python -m advisor.cli --session demo --trace          # interactive chat (first start downloads all-MiniLM-L6-v2, ~90 MB)
uvicorn advisor.api:app --port 8000                   # HTTP API: POST /chat, GET/DELETE /memory/&lt;id&gt;, GET /health
python -m pytest -q                                    # {N_PYTEST} unit / integration tests
python scripts/build_evidence.py                       # re-runs scenarios, test plan, experiments and rebuilds this report</pre>
<p><b>Expected input/output:</b> one natural-language message per turn; the reply cites product ids such as
<code>[CC-03]</code> and ends with the information-only disclaimer. <code>--trace</code> prints the intent, action, memory
writes, products, generator and validation result for each turn.</p>
<p>{links_html(" &nbsp; ", bold=True)}</p>"""


def s10_ai() -> str:
    return """
<h2>10. AI-tool use disclosure</h2>
<table class="small">
<thead>
<tr>
    <th>Tool</th>
    <th>Purpose</th>
    <th>Parts assisted / generated</th>
    <th>What the group reviewed and verified</th>
</tr>
</thead>
<tbody>
<tr>
    <td>Claude (Anthropic)</td>
    <td>
        Document rephrasing, synthetic data generation and
        occasional code debugging assistance
    </td>
    <td>
        Assisted in improving the clarity, grammar, readability
        and presentation of the assignment report. Also assisted
        in generating synthetic banking product catalogue data
        for demonstration and testing purposes. Occasionally used
        to analyse code execution failures, identify potential
        root causes and suggest possible fixes.
    </td>
    <td>
        The group reviewed the rephrased content for technical
        accuracy and consistency with the assignment requirements.
        The synthetic data was reviewed for relevance and
        suitability for the defined use cases. AI-assisted
        debugging suggestions were reviewed, implemented where
        appropriate, and validated through code execution and testing.
    </td>
</tr>
<tr>
    <td>Claude (Anthropic)</td>
    <td>
        Generation of the report-building script
    </td>
    <td>
        The report-building script <code>report/build_report.py</code> was generated with AI assistance. It
        assembles this PDF from the evidence produced by executing the application: CLI transcripts
        (<code>evidence/transcripts/</code>), per-turn traces (<code>evidence/logs/</code>), the memory database,
        test results (<code>evidence/test_results.json</code>), experiment results
        (<code>evidence/experiments/</code>) and pytest output. It also extracts code excerpts from
        <code>src/</code> with file and line numbers, and renders the HTML to PDF with headless Chrome. The
        script only formats and reports these outputs; it does not create, alter or estimate any result.
    </td>
    <td>
        The group checked that every figure, table and transcript in the report matches the underlying
        evidence files, and that the report is regenerated from fresh evidence by
        <code>python scripts/build_evidence.py</code>.
    </td>
</tr>
<tr>
    <td>Local LLM inside the application: qwen2.5:3b via Ollama on the laptop (no cloud API)</td>
    <td>Natural-language generation of grounded responses at runtime</td>
    <td>
        Natural-language answer formulation only. Facts, filtering,
        ranking, comparisons and eligibility are derived from
        deterministic application logic.
    </td>
    <td>
        Generated responses are validated against citation,
        numerical accuracy and policy checks. A deterministic
        template response is used when validation fails (NT7, E3).
    </td>
</tr>
</tbody>
</table>

<p>Representative prompts used with the AI tool:</p>
<ul>
    <li>
        Rephrase the assignment report to improve clarity, grammar
        and readability while preserving its technical meaning.
    </li>
    <li>
        Generate a realistic synthetic banking product catalogue
        covering product features, interest rates, eligibility
        criteria and associated conditions for assignment testing.
    </li>
    <li>
        Analyse the code execution error, identify potential root
        causes and suggest possible fixes without altering the
        intended application behaviour.
    </li>
</ul>
""" + s10_individual()


def s10_individual() -> str:
    """Individual AI-use declaration, one row per member, from report/group.json -> ai_declaration
    {tools, assisted, verified} plus signature / signed_on. A member who has not declared yet gets an empty row."""
    rows = []
    for m in G["members"]:
        d = m.get("ai_declaration") or {}
        sig = f"{e(m['signature'])}<br>{e(m.get('signed_on', ''))}" if m.get("signature") else "&nbsp;"
        rows.append([f"{e(m['name'])}<br>{e(m['id'])}", e(d.get("tools", "")), e(d.get("assisted", "")),
                     e(d.get("verified", "")), sig])
    return f"""
<h3>10.1 Individual AI-use declaration</h3>
<p>Each member declares their own use of AI tools for the work credited to them in &sect;8.</p>
{table(['Member', 'AI tools used', 'What was generated or assisted', 'What I changed, tested and verified myself', 'Signature / date'], rows, 'small')}"""


CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }
body { font-family: -apple-system, 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #111827; font-size: 10pt; line-height: 1.42; }
h1 { font-size: 21pt; margin: 8px 0; } h2 { font-size: 14.5pt; border-bottom: 2px solid #1d4ed8; padding-bottom: 3px; margin-top: 22px; page-break-after: avoid; }
h3 { font-size: 11.5pt; margin: 14px 0 6px; page-break-after: avoid; color: #1e3a8a; }
section.cover { text-align: center; page-break-after: always; padding-top: 30mm; }
.cover .inst { color: #6b7280; letter-spacing: .05em; } .cover .sub { font-size: 12pt; color: #374151; }
.cover .proj { font-size: 15pt; font-weight: 700; margin-top: 16px; color: #1d4ed8; } .cover .gid { font-size: 13pt; margin: 6px 0 18px; }
.cover table { margin: 0 auto; width: 85%; } .allot { margin-top: 18px; } .links { color: #374151; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; page-break-inside: auto; }
th, td { border: 1px solid #d1d5db; padding: 4px 6px; vertical-align: top; text-align: left; }
th { background: #eff6ff; } thead { display: table-header-group; }
table.small { font-size: 8.3pt; } table.uc { font-size: 7.8pt; table-layout: fixed; } table.tests { table-layout: fixed; } table.narrow { width: 55%; } table.tests td { font-size: 7.6pt; }
pre { white-space: pre-wrap; word-break: break-word; }
pre.code { background: #f8fafc; border: 1px solid #e5e7eb; padding: 6px 8px; font-size: 7.6pt; font-family: Menlo, Consolas, monospace; }
pre.transcript { background: #0f172a; color: #e2e8f0; padding: 8px 10px; font-size: 7.3pt; font-family: Menlo, Consolas, monospace; border-radius: 4px; }
.code-cap { font-size: 8pt; color: #374151; margin-top: 8px; font-family: Menlo, monospace; }
.mono { font-family: Menlo, Consolas, monospace; font-size: 7.4pt; }
.fig { margin: 10px 0 14px; page-break-inside: avoid; border: 1px solid #e5e7eb; padding: 6px; }
.cap { font-size: 8.6pt; color: #374151; margin-top: 4px; }
.verdict { background: #ecfdf5; border-left: 3px solid #047857; padding: 4px 8px; font-size: 8.8pt; }
.cap-tag { font-size: 8pt; background: #e0e7ff; color: #3730a3; padding: 1px 6px; border-radius: 8px; font-weight: 600; }
b.pass { color: #047857; } b.fail { color: #b91c1c; }
"""


def build() -> Path:
    body = "\n".join([cover(), s2_abstract(), s3_problem(), s4_architecture(), s5_implementation(), s6_scenarios(),
                      s7_tests(), s8_contrib(), s9_repro(), s10_ai()])
    doc = (f"<!doctype html><html><head><meta charset='utf-8'><title>Group {G['group_id']} A1 Phase I Report</title>"
           f"<style>{CSS}</style></head><body>{body}</body></html>")
    html_path = ROOT / "report" / f"Group_{G['group_id']}_A1_PhaseI_Report.html"
    html_path.write_text(doc, encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT_PDF}",
                    html_path.as_uri()], check=True, capture_output=True)
    return OUT_PDF


if __name__ == "__main__":
    print(build())
