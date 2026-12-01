"""The two D2 diagrams as hand-laid-out SVG (no Graphviz dependency). Written to docs/*.svg and embedded in the report."""

from __future__ import annotations

from html import escape

INK, MUTED, ACCENT, MEM, RET, GEN, BG = "#1f2937", "#6b7280", "#1d4ed8", "#b45309", "#047857", "#7c3aed", "#ffffff"

DEFS = f"""<defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker>
<marker id="ahm" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0,0 L10,5 L0,10 z" fill="{MEM}"/></marker></defs>"""


def box(x, y, w, h, title, lines=(), color=INK, fill="#f9fafb", title_size=13):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{color}" stroke-width="1.6"/>',
           f'<text x="{x + w / 2}" y="{y + 19}" text-anchor="middle" font-size="{title_size}" font-weight="700" fill="{color}">{escape(title)}</text>']
    for i, ln in enumerate(lines):
        out.append(f'<text x="{x + w / 2}" y="{y + 37 + i * 15}" text-anchor="middle" font-size="10.5" fill="{INK}">{escape(ln)}</text>')
    return "\n".join(out)


def arrow(x1, y1, x2, y2, label="", color=INK, dashed=False, lx=None, ly=None, anchor="middle", marker="ah", both=False):
    dash = ' stroke-dasharray="5,4"' if dashed else ""
    start = f' marker-start="url(#{marker})"' if both else ""
    s = (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.5"{dash}'
         f' marker-end="url(#{marker})"{start}/>')
    if label:
        lx = (x1 + x2) / 2 if lx is None else lx
        ly = (y1 + y2) / 2 - 5 if ly is None else ly
        for i, part in enumerate(label.split("\n")):
            s += (f'<text x="{lx}" y="{ly + i * 12}" text-anchor="{anchor}" font-size="9.5" fill="{color}" '
                  f'font-style="italic">{escape(part)}</text>')
    return s


def badge(x, y, text, color):
    w = 12 + 6.2 * len(text)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="16" rx="8" fill="{color}"/>'
            f'<text x="{x + w / 2}" y="{y + 11.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">{escape(text)}</text>')


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" '
            f'font-family="Helvetica, Arial, sans-serif" role="img" aria-label="{escape(title)}">{DEFS}'
            f'<rect width="{w}" height="{h}" fill="{BG}"/>{body}</svg>')


def architecture_svg() -> str:
    b = []
    b.append(box(10, 235, 110, 90, "User", ["CLI (advisor.cli)", "or REST API", "(advisor.api)"]))
    b.append(box(175, 235, 140, 90, "Input processing", ["normalise, length limit,", "empty-input check,", "PII redaction"], ACCENT))
    b.append(box(360, 205, 220, 150, "Orchestrator (L1-L3)", ["goal/action loop per turn:", "criteria extraction", "intent rules ->",
                                                              "search | detail | compare |", "memory ops | refuse | clarify",
                                                              "topic carry-over"], ACCENT, "#eff6ff", 14))
    b.append(box(360, 20, 220, 120, "L5 Memory (SQLite)", ["long-term criteria profile", "+ profile_events audit trail",
                                                           "working state: shortlist, focus,", "last topical query; turns"], MEM, "#fffbeb"))
    b.append(box(680, 205, 170, 110, "L6 Retrieval", ["query + remembered context", "FAISS IndexFlatIP (cosine)", "category & eligibility filters",
                                                      "preference boost, sort"], RET, "#ecfdf5"))
    b.append(box(875, 205, 118, 110, "Knowledge", ["31 synthetic products", "155 section chunks", "all-MiniLM-L6-v2", "384-d vectors"], RET, "#ecfdf5"))
    b.append(box(680, 395, 170, 95, "Response generation", ["LLM (OpenAI / Groq / Gemini)", "grounded prompt + evidence", "or deterministic templates"], GEN, "#f5f3ff"))
    b.append(box(360, 395, 220, 95, "Output validation", ["[ID] citations valid", "numbers grounded in evidence", "policy check; disclaimer",
                                                          "fail -> template answer"], GEN, "#f5f3ff"))
    b.append(box(875, 410, 118, 65, "Trace log", ["logs/traces.jsonl", "stage latency, checks"], MUTED))
    # flows
    b.append(arrow(120, 270, 175, 270, "message"))
    b.append(arrow(315, 270, 360, 270, "text", lx=337))
    b.append(arrow(430, 205, 430, 140, "READ profile,\nshortlist, focus,\nlast turns", MEM, marker="ahm", lx=436, ly=160, anchor="start"))
    b.append(arrow(510, 140, 510, 205, "WRITE criteria\n(+audit), shortlist,\nfocus, turn", MEM, marker="ahm", lx=516, ly=160, anchor="start"))
    b.append(arrow(580, 250, 680, 250, "query + profile"))
    b.append(arrow(680, 290, 580, 290, "SearchResult", lx=630, ly=304))
    b.append(arrow(850, 260, 875, 260, "", RET, both=True))
    b.append(arrow(560, 355, 720, 395, "evidence chunks,\nprofile, history", lx=665, ly=362, anchor="start"))
    b.append(arrow(680, 445, 580, 445, "draft answer"))
    b.append(arrow(360, 445, 65, 445, "validated reply (+ trace line)"))
    b.append(arrow(65, 445, 65, 325))
    b.append(arrow(850, 442, 875, 442, "", MUTED, dashed=True))
    b.append(badge(590, 30, "R/W = where conversation state is read / updated", MEM))
    return svg(1000, 500, "\n".join(b), "Overall architecture")


def components_svg() -> str:
    b = []
    y0 = 20
    steps = [
        ("1", "preprocess()", "preprocess.py", "Preprocessed(text, empty, truncated, pii)", None, ACCENT),
        ("2", "MemoryStore.get_profile / get_state / recent_turns", "memory/store.py", "profile dict, shortlist, focus, window", "READ", MEM),
        ("3", "extract() -> update_profile()", "memory/extractor.py", "Extraction(updates, forget, sort_by) + profile_events", "WRITE", MEM),
        ("4", "Advisor._classify()", "orchestrator.py", "intent + Resolution(product_ids, method, error)", None, ACCENT),
    ]
    for i, (n, fn, f, out, state, col) in enumerate(steps):
        y = y0 + i * 62
        b.append(box(40, y, 420, 50, f"{n}. {fn}", [f"{f}  ->  {out}"], col, "#f9fafb", 12))
        if state:
            b.append(badge(470, y + 17, state, MEM))
        if i < len(steps) - 1:
            b.append(arrow(250, y + 50, 250, y + 62))
    # branches
    by = y0 + 4 * 62 + 20
    b.append(arrow(250, y0 + 3 * 62 + 50, 250, by))
    branches = [
        ("search", ["ProductSearcher.search()", "topic carry-over, filters", "threshold 0.45 guard"], RET),
        ("detail", ["references.resolve()", "product_evidence(sections)", "eligibility_check()"], RET),
        ("compare", ["resolve() vs shortlist", "compare_table()", "+ grounded summary"], RET),
        ("memory ops", ["show_memory / forget", "reset (audited)"], MEM),
        ("control", ["refuse / clarify / greet", "help / reject input", "(templates, no LLM)"], ACCENT),
    ]
    bw, gap = 172, 12
    total = len(branches) * bw + (len(branches) - 1) * gap
    x0 = 500 - total / 2 + 30
    b.append(f'<line x1="{x0 + bw / 2}" y1="{by}" x2="{x0 + (len(branches) - 1) * (bw + gap) + bw / 2}" y2="{by}" stroke="{INK}" stroke-width="1.5"/>')
    b.append(f'<line x1="250" y1="{by}" x2="{x0 + bw / 2}" y2="{by}" stroke="{INK}" stroke-width="1.5"/>')
    for i, (name, lines, col) in enumerate(branches):
        x = x0 + i * (bw + gap)
        b.append(arrow(x + bw / 2, by, x + bw / 2, by + 18))
        b.append(box(x, by + 18, bw, 80, f"5. {name}", lines, col, "#f9fafb", 12))
    b.append(badge(x0 + 2 * (bw + gap) - 74, by + 104, "WRITE shortlist / focus", MEM))
    gy = by + 140
    b.append(arrow(x0 + bw / 2, by + 98, x0 + bw / 2, gy))
    b.append(arrow(x0 + bw * 1.5 + gap, by + 98, x0 + bw * 1.5 + gap, gy))
    b.append(arrow(x0 + bw * 2.5 + 2 * gap, by + 98, x0 + bw * 2.5 + 2 * gap, gy))
    tail = [
        ("6", "ResponseGenerator.grounded()", "generation/generator.py", "LLM via llm.py with prompts.py, else templates.py -> GenResult", None, GEN),
        ("7", "validate()", "generation/validator.py", "ValidationResult(ok, checks, issues); fail -> template answer", None, GEN),
        ("8", "Advisor._finish()", "orchestrator.py", "ChatResponse to CLI/API; add_turn(); JSONL trace with stage latency", "WRITE", MEM),
    ]
    for i, (n, fn, f, out, state, col) in enumerate(tail):
        y = gy + i * 62
        b.append(box(40 + 230, y, 520, 50, f"{n}. {fn}", [f"{f}  ->  {out}"], col, "#f9fafb", 12))
        if state:
            b.append(badge(800, y + 17, state, MEM))
        if i < len(tail) - 1:
            b.append(arrow(530, y + 50, 530, y + 62))
    b.append(f'<line x1="{x0 + bw / 2}" y1="{gy}" x2="{x0 + bw * 2.5 + 2 * gap}" y2="{gy}" stroke="{INK}" stroke-width="1.5"/>')
    b.append(f'<text x="{x0 + (len(branches) - 1) * (bw + gap) + bw / 2}" y="{by + 112}" text-anchor="middle" font-size="9.5" '
             f'fill="{MUTED}" font-style="italic">memory ops / control reply directly -> 8</text>')
    h = gy + 3 * 62 + 10
    return svg(1000, h, "\n".join(b), "Component-level turn flow")


if __name__ == "__main__":
    from pathlib import Path
    docs = Path(__file__).resolve().parents[1] / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "architecture.svg").write_text(architecture_svg())
    (docs / "components.svg").write_text(components_svg())
    print("wrote docs/architecture.svg, docs/components.svg")
