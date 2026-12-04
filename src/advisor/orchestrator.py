"""L1-L3 conversation workflow: the goal/action loop that ties preprocessing, memory (L5), retrieval (L6),
generation and validation together.

Per turn:
  1. preprocess + validate input (empty / too long / PII redaction)
  2. READ memory: profile, shortlist, focus product, recent turns
  3. extract criteria from the utterance and WRITE them to memory (profile_events audit)
  4. classify the intent with explicit rules
  5. decide the action (goal: give the user grounded product information that fits their criteria):
        search | detail | compare | show_memory | forget | reset | clarify | refuse | greet | help
  6. execute the action (retrieval / reference resolution / deterministic rules)
  7. generate the answer (LLM, validated) or a deterministic template; WRITE shortlist / focus to memory
  8. persist the turn and append a JSON trace with per-stage latency

Owner: Ram Prasad M (2025aa05720)
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from advisor import preprocess as pre
from advisor.config import Settings, get_settings
from advisor.generation import templates as T
from advisor.generation.generator import ResponseGenerator
from advisor.generation.llm import LLMClient
from advisor.memory import extractor, references
from advisor.memory.store import MemoryStore
from advisor.retrieval.index import VectorIndex
from advisor.retrieval.ingest import load_catalogue
from advisor.retrieval.search import ProductSearcher

# ----------------------------------------------------------------------------------------- intent rules
RE_RESET = re.compile(r"^(?:/reset|reset|start over|start again|new conversation)\b|\b(?:forget|clear|erase) (?:everything|all)\b")
RE_MEMORY = re.compile(r"^/memory\b|what do you (?:remember|know)|what have i told you|what did i (?:say|tell)|my (?:profile|criteria|saved details)")
RE_HELP = re.compile(r"^(?:/help|help|what can you do|how does this work|how do i use)")
RE_GREETING = re.compile(r"^(?:hi|hello|hey|hii+|good (?:morning|afternoon|evening)|namaste)\b")
RE_CLOSING = re.compile(r"^(?:thanks|thank you|thx|bye|goodbye|that's all|ok thanks)\b")
RE_COMPARE = re.compile(r"\b(?:compare|comparison|difference|differ|versus|vs\.?|which is better|better between|side by side)\b")
RE_DETAIL_CUE = re.compile(
    r"\b(?:fees?|charges?|eligib\w*|qualify|interest|rates?|features?|benefits?|tell me (?:more )?about|more about|"
    r"details?|what about|how about|explain|minimum|lounge|cashback|tenure|penalty|withdraw\w*|documents?|"
    r"am i eligible|can i (?:get|apply)|lock[- ]in|foreclosure|prepayment|rewards?|insurance)\b")
RE_SEARCH_CUE = re.compile(r"\b(?:show|find|suggest|recommend|looking for|look for|want|need|options?|which|best|any|list|search|available|offer)\b")
RE_MORE = re.compile(r"\b(?:more|other|another|else|alternatives?|options?)\b")
RE_BANKING = re.compile(r"\b(?:loans?|deposits?|accounts?|cards?|bank\w*|interest|savings?|emi|fd|rd|credit|debit)\b")
OOS_RULES: list[tuple[str, re.Pattern]] = [
    ("investment_advice", re.compile(r"\b(?:stocks?|shares?|equity|equities|mutual funds?|sip|crypto\w*|bitcoin|ethereum|nifty|sensex|"
                                     r"portfolio|where (?:should|do|can) i invest|should i invest|how (?:should|do) i invest|"
                                     r"invest (?:my|in)|trading)\b")),
    ("approval", re.compile(r"\b(?:will|would|can|could)\b.{0,40}\b(?:approved|sanctioned|accepted)\b|"
                            r"guarantee\w*|chances of (?:approval|getting)|\bget approval\b")),
    ("account_action", re.compile(r"\b(?:my (?:account )?balance|check (?:my )?balance|transfer (?:money|funds|rs|₹|\d)|block my card|"
                                  r"my statement|pay my (?:bill|emi)|apply (?:for me|on my behalf)|open (?:an? |the )?account for me)\b")),
    ("off_topic", re.compile(r"\b(?:weather|cricket|football|recipe|joke|poem|politics|news|python code|write code|movie review)\b")),
]
CONSTRAINT_KEYS = {"monthly_income_inr", "age", "senior_citizen", "max_annual_fee_inr", "max_min_balance_inr",
                   "min_rate_pct", "max_rate_pct", "tenure_months", "amount_inr"}
ASPECT_SECTIONS = {
    "fees": r"\bfees?\b|charges?|penalt|foreclosure|prepayment|cost",
    "eligibility": r"eligib|qualify|can i (?:get|apply)|age|income|documents?|who can",
    "interest": r"interest|\brates?\b|returns?|\bemi\b",
    "features": r"features?|benefits?|lounge|cashback|rewards?|insurance|withdraw",
}


@dataclass
class ChatResponse:
    text: str
    session_id: str
    turn: int
    intent: str
    action: str
    products: list[str] = field(default_factory=list)
    memory_changes: list[dict] = field(default_factory=list)
    generator: str = "rules"
    validation: dict | None = None
    fallback_reason: str | None = None
    notices: list[str] = field(default_factory=list)
    latency_ms: dict[str, float] = field(default_factory=dict)
    trace_id: str = ""
    extra: dict = field(default_factory=dict)   # retrieval / validation details for the trace

    def to_dict(self) -> dict:
        return asdict(self)

    def trace_line(self) -> str:
        mem = ", ".join(
            f"{'-' if c['action'] == 'forget' else '+'}{c['key']}" + ("" if c["action"] == "forget" else f"={c['new']}")
            for c in self.memory_changes) or "none"
        val = "n/a" if self.validation is None else ("ok" if self.validation.get("ok") else "FAILED")
        return (f"[trace] intent={self.intent} action={self.action} memory: {mem} | products={self.products or '-'} | "
                f"generator={self.generator} validation={val} | {self.latency_ms.get('total', 0):.0f} ms")


class Advisor:
    """The conversational application. One instance serves many sessions (CLI, API and tests share it)."""

    def __init__(self, settings: Settings | None = None, llm: LLMClient | None = None):
        self.s = settings or get_settings()
        t0 = time.perf_counter()
        self.products = load_catalogue(self.s.catalogue_path)
        self.index = VectorIndex.load_or_build(self.s.index_dir, self.s.catalogue_path, self.s.embedding_model)
        self.searcher = ProductSearcher(self.index, self.products, self.s.top_k_chunks, self.s.min_similarity)
        self.memory = MemoryStore(self.s.memory_db)
        self.llm = llm or LLMClient(self.s)
        self.generator = ResponseGenerator(self.llm, self.products)
        self.index.search("warm up", 1)  # load the embedding model now, not on the first user turn
        self.startup_ms = (time.perf_counter() - t0) * 1000
        self._seen_sessions: set[str] = set()   # sessions already active in this process

    # ------------------------------------------------------------------------------------- public API
    def chat(self, session_id: str, message: str) -> ChatResponse:
        timings: dict[str, float] = {}
        t_all = time.perf_counter()
        existed = self.memory.ensure_session(session_id)
        # "returning" = the session has stored memory from an earlier process run (cross-session recall)
        returning = existed and session_id not in self._seen_sessions
        self._seen_sessions.add(session_id)
        turn = self.memory.next_turn_no(session_id)

        # 1. preprocess
        t = time.perf_counter()
        p = pre.preprocess(message, self.s.max_input_chars)
        timings["preprocess"] = _ms(t)
        notices = []
        if p.truncated:
            notices.append(f"Your message was longer than {self.s.max_input_chars} characters, so I only read the first part.")
        if p.pii:
            notices.append(T.pii_warning(p.pii))
        if p.empty:
            resp = ChatResponse("I didn't receive a question. Please type what you're looking for, e.g. "
                                "\"a zero balance savings account\".", session_id, turn, "empty", "reject_input",
                                notices=notices)
            return self._finish(resp, p.text or "", timings, t_all)

        # 2-3. read memory, extract + write criteria
        t = time.perf_counter()
        ex = extractor.extract(p.text)
        profile_before = self.memory.get_profile(session_id)
        changes: list[dict] = []
        if not RE_RESET.search(p.text.lower()) and not ex.forget_all and not ex.forget:
            new_cat = ex.updates.get("category")
            if new_cat and profile_before.get("category") not in (None, new_cat) and "preferences" in profile_before:
                # preferences are topic-specific ("lounge" for cards); user facts (income, age) are kept
                changes += self.memory.forget(session_id, ["preferences"], turn)
            changes += self.memory.update_profile(session_id, ex.updates, turn)
        profile = self.memory.get_profile(session_id)
        shortlist = self.memory.get_state(session_id, "shortlist", [])
        focus = self.memory.get_state(session_id, "focus")
        history = self.memory.recent_turns(session_id, self.s.history_window)
        timings["memory"] = _ms(t)

        # 4. intent
        intent, oos_kind, resolution = self._classify(p.text, ex, profile, shortlist, focus)

        # 5-7. act
        handler = getattr(self, f"_do_{intent}")
        resp: ChatResponse = handler(session_id=session_id, turn=turn, text=p.text, ex=ex, profile=profile,
                                     profile_before=profile_before, shortlist=shortlist, focus=focus,
                                     history=history, resolution=resolution, oos_kind=oos_kind,
                                     returning=returning, timings=timings)
        resp.memory_changes = changes + resp.memory_changes
        resp.notices = notices + resp.notices
        return self._finish(resp, p.text, timings, t_all)

    # ------------------------------------------------------------------------------------- intent rules
    def _classify(self, text: str, ex: extractor.Extraction, profile: dict, shortlist: list[str], focus: str | None):
        t = text.lower()
        res = references.Resolution()
        if RE_RESET.search(t) or ex.forget_all:
            return "reset", None, res
        if ex.forget:
            return "forget", None, res
        if RE_MEMORY.search(t):
            return "show_memory", None, res
        for kind, rx in OOS_RULES:
            if rx.search(t):
                return "refuse", kind, res
        if RE_HELP.search(t):
            return "help", None, res
        if RE_GREETING.search(t) and len(t.split()) <= 4 and not ex.updates:
            return "greet", None, res
        if RE_CLOSING.search(t) and len(t.split()) <= 5:
            return "close", None, res
        if RE_COMPARE.search(t):
            return "compare", None, references.resolve(text, shortlist, focus, self.products)
        if ex.sort_by:
            return "search", None, res
        res = references.resolve(text, shortlist, focus, self.products)
        if res.error and res.method in ("ordinal", "all"):
            return "bad_reference", None, res
        # by product name only for pure questions: no new constraints ("my salary ... minimum balance" must not
        # resolve to "Salary Account" / "Balance Transfer"); naming the category or a preference is fine
        by_name_ok = res.method == "name" and not (set(ex.updates) - {"category", "preferences"}) and RE_DETAIL_CUE.search(t)
        if res.product_ids and (res.method in ("explicit_id", "ordinal", "focus") or by_name_ok):
            return "detail", None, res
        if ex.updates or RE_SEARCH_CUE.search(t) or RE_BANKING.search(t):
            return "search", None, res
        return "clarify", None, res

    # ------------------------------------------------------------------------------------- actions
    def _do_search(self, session_id, turn, text, ex, profile, timings, history, **_) -> ChatResponse:
        category = profile.get("category")
        stated_category = "category" in ex.updates          # category named in THIS turn (lexical evidence)
        family = extractor.product_family(text)
        categories: set[str] | None = {category} if category else None
        if family and not stated_category and (not category or category not in family[1]):
            # topic shift to a product family: "do you have any loans for ..." while a card was remembered
            categories = family[1]
        if not categories and not profile.get("preferences"):
            return ChatResponse(T.clarify_category(profile), session_id, turn, "search", "clarify_category")

        # Topic carry-over: a turn that only adds constraints ("my income is 80,000"), only asks for a ranking
        # ("which pays the most?") or just asks for "other options" has no topical content of its own, so the last
        # topical query of the same category is reused for the semantic part; the new constraints act as filters.
        last_q = self.memory.get_state(session_id, "last_query")
        last_cat = self.memory.get_state(session_id, "last_query_category")
        constraint_only = bool(ex.updates) and set(ex.updates) <= CONSTRAINT_KEYS
        ranking_only = bool(ex.sort_by) and not ({"category", "preferences"} & set(ex.updates))
        more_only = not ex.updates and len(text.split()) <= 8 and bool(RE_MORE.search(text.lower()))
        same_topic = categories == {category} and last_cat == category
        if (constraint_only or ranking_only or more_only) and last_q and same_topic:
            query_text, carried = last_q, True
        else:
            query_text, carried = text, False
            if categories == {category}:
                self.memory.set_state(session_id, "last_query", text)
                self.memory.set_state(session_id, "last_query_category", category)
        t = time.perf_counter()
        result = self.searcher.search(query_text, profile, ex.sort_by, self.s.top_n_products, categories)
        timings["retrieval"] = _ms(t)
        trace_extra = {"query": result.query, "topic_carried_over": carried,
                       "best_similarity": round(result.best_similarity, 3),
                       "excluded": result.excluded, "filters": result.applied_filters}
        # Out-of-catalogue guard: when the category was not named in this turn (it comes from memory, a family word
        # or preferences), the user's own words must be semantically close to some product; otherwise we say so
        # instead of showing loosely related products. Threshold calibrated in scripts/experiments.py.
        if not (stated_category or carried) and result.best_similarity < self.s.min_similarity:
            r = ChatResponse(T.low_confidence(result.best_similarity), session_id, turn, "search", "insufficient_evidence")
            r.extra = trace_extra
            return r
        if not result.hits:
            if categories != {category}:
                r = ChatResponse(T.clarify_category(profile), session_id, turn, "search", "clarify_category")
            else:
                r = ChatResponse(T.no_results(result, profile), session_id, turn, "search", "no_match_after_filters")
            r.extra = trace_extra
            return r
        products = [h.product for h in result.hits]
        evidence = {}
        for h in result.hits:                      # top-2 matching sections + the overview for context
            ev = list(h.evidence[:2])
            overview = self.index.chunks[self.index.by_product[h.pid][0]]
            if all(c.chunk_id != overview.chunk_id for c, _ in ev):
                ev.append((overview, 0.0))
            evidence[h.pid] = ev
        notes = []
        if result.excluded:
            # counts and reasons only - no product ids, so the LLM cannot cite products outside the evidence
            n = len({pid for ids in result.excluded.values() for pid in ids})
            notes.append(f"{n} other product(s) were excluded by the user's criteria ({'; '.join(result.excluded)}); "
                         "they are not in EVIDENCE and must not be named.")
        if ex.sort_by:
            notes.append(f"The products are already sorted by {ex.sort_by.replace('_', ' ')} for this user.")
        t = time.perf_counter()
        gen = self.generator.grounded("recommend", text, products, evidence, profile, history,
                                      T.recommend(result, profile, evidence), notes)
        timings["generation"] = _ms(t)
        self.memory.set_state(session_id, "shortlist", result.ids)
        self.memory.set_state(session_id, "focus", result.ids[0] if len(result.ids) == 1 else None)
        r = self._from_gen(gen, session_id, turn, "search", "retrieve_and_recommend", result.ids)
        r.extra.update(trace_extra)
        return r

    def _do_detail(self, session_id, turn, text, profile, history, resolution, timings, **_) -> ChatResponse:
        ids = resolution.product_ids[:3]
        t_low = text.lower()
        sections = [s for s, rx in ASPECT_SECTIONS.items() if re.search(rx, t_low)]
        t = time.perf_counter()
        evidence = self.searcher.product_evidence(text, ids, per_product=2, sections=sections)
        timings["retrieval"] = _ms(t)
        products = [self.products[i] for i in ids]
        include_elig = "eligibility" in sections
        t = time.perf_counter()
        gen = self.generator.grounded("detail", text, products, evidence, profile, history,
                                      T.detail(products, evidence, profile, include_elig))
        timings["generation"] = _ms(t)
        if len(ids) == 1:
            self.memory.set_state(session_id, "focus", ids[0])
        r = self._from_gen(gen, session_id, turn, "detail", f"answer_about_products ({resolution.method})", ids)
        r.extra.update({"sections": sections, "evidence": {k: [c.chunk_id for c, _ in v] for k, v in evidence.items()}})
        return r

    def _do_compare(self, session_id, turn, text, profile, shortlist, history, resolution, timings, **_) -> ChatResponse:
        if resolution.error:
            return ChatResponse(T.clarify_reference(resolution.error), session_id, turn, "compare", "clarify_reference")
        ids = resolution.product_ids
        if len(ids) < 2 and len(shortlist) >= 2 and resolution.method == "none":
            ids = shortlist[:2]                       # "compare them" without a pronoun match -> top two shown
        if len(ids) < 2:
            return ChatResponse(T.clarify_reference("I need at least two products to compare."), session_id, turn,
                                "compare", "clarify_reference")
        ids = ids[:3]
        products = [self.products[i] for i in ids]
        t = time.perf_counter()
        evidence = self.searcher.product_evidence(text, ids, per_product=2)
        timings["retrieval"] = _ms(t)
        table = T.compare_table(products, profile)
        t = time.perf_counter()
        gen = self.generator.grounded("compare", text, products, evidence, profile, history,
                                      T.compare_summary(products, profile))
        timings["generation"] = _ms(t)
        r = self._from_gen(gen, session_id, turn, "compare", f"compare_products ({resolution.method or 'shortlist'})", ids)
        r.text = f"{table}\n\n{r.text}"
        return r

    def _do_bad_reference(self, session_id, turn, resolution, **_) -> ChatResponse:
        return ChatResponse(T.clarify_reference(resolution.error), session_id, turn, "detail", "clarify_reference")

    def _do_show_memory(self, session_id, turn, profile, shortlist, returning, **_) -> ChatResponse:
        return ChatResponse(T.memory_view(profile, shortlist, self.products, returning), session_id, turn,
                            "show_memory", "read_memory")

    def _do_forget(self, session_id, turn, ex, **_) -> ChatResponse:
        changes = self.memory.forget(session_id, ex.forget, turn)
        return ChatResponse(T.forgot(changes, self.memory.get_profile(session_id)), session_id, turn, "forget",
                            "delete_memory", memory_changes=changes)

    def _do_reset(self, session_id, turn, **_) -> ChatResponse:
        changes = self.memory.reset(session_id, turn)
        return ChatResponse(T.reset_done(), session_id, turn, "reset", "reset_memory", memory_changes=changes)

    def _do_refuse(self, session_id, turn, oos_kind, **_) -> ChatResponse:
        return ChatResponse(T.out_of_scope(oos_kind), session_id, turn, "out_of_scope", f"refuse ({oos_kind})")

    def _do_greet(self, session_id, turn, profile, returning, **_) -> ChatResponse:
        return ChatResponse(T.greeting(returning, profile), session_id, turn, "greeting", "greet")

    def _do_help(self, session_id, turn, **_) -> ChatResponse:
        return ChatResponse(T.help_text(), session_id, turn, "help", "help")

    def _do_close(self, session_id, turn, **_) -> ChatResponse:
        return ChatResponse("You're welcome! Your criteria are saved for this session if you come back.",
                            session_id, turn, "closing", "close")

    def _do_clarify(self, session_id, turn, profile, **_) -> ChatResponse:
        return ChatResponse(T.clarify_category(profile), session_id, turn, "unknown", "clarify_category")

    # ------------------------------------------------------------------------------------- helpers
    @staticmethod
    def _from_gen(gen, session_id, turn, intent, action, ids) -> ChatResponse:
        return ChatResponse(gen.text, session_id, turn, intent, action, ids, generator=gen.generator,
                            validation={"ok": gen.validation.ok, "checks": gen.validation.checks,
                                        "issues": gen.validation.issues},
                            fallback_reason=gen.fallback_reason,
                            latency_ms={"llm": round(gen.llm_latency_ms, 1)} if gen.llm_latency_ms else {},
                            extra={k: v for k, v in (("tokens", gen.tokens), ("rejected_llm_text", gen.rejected_llm_text)) if v})

    def _finish(self, resp: ChatResponse, user_text: str, timings: dict, t_all: float) -> ChatResponse:
        if resp.notices:
            resp.text = "\n".join(resp.notices) + "\n\n" + resp.text
        timings["total"] = _ms(t_all)
        resp.latency_ms = {**resp.latency_ms, **{k: round(v, 1) for k, v in timings.items()}}
        resp.trace_id = uuid.uuid4().hex[:12]
        self.memory.add_turn(resp.session_id, resp.turn, "user", user_text, resp.intent)
        self.memory.add_turn(resp.session_id, resp.turn, "assistant", resp.text, resp.intent,
                             {"action": resp.action, "products": resp.products, "generator": resp.generator})
        self._trace(resp, user_text)
        return resp

    def _trace(self, resp: ChatResponse, user_text: str) -> None:
        rec: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trace_id": resp.trace_id,
            "session": resp.session_id, "turn": resp.turn, "user": user_text, "intent": resp.intent,
            "action": resp.action, "products": resp.products, "memory_changes": resp.memory_changes,
            "generator": resp.generator, "validation": resp.validation, "fallback_reason": resp.fallback_reason,
            "latency_ms": resp.latency_ms, "llm_provider": self.s.llm_provider if self.llm.enabled else None,
            "llm_model": self.s.resolved_model if self.llm.enabled else None,
        }
        rec.update(resp.extra)
        path = Path(self.s.trace_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")


def _ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000
