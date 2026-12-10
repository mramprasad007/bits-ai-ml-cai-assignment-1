"""Create the single LMS upload: <A1 folder>/Group_83_A1_PhaseI.zip

    python scripts/package_submission.py                        # final ZIP (refuses while placeholders remain)
    python scripts/package_submission.py --allow-placeholders   # draft ZIP, named ..._DRAFT.zip

The brief requires everything "organized into one folder, compressed into a single ZIP file". The ZIP therefore holds
one top-level folder, Group_83_A1_PhaseI/, with the report PDF directly inside it (the first thing an evaluator sees
after unzipping) and again under report/:

    Group_83_A1_PhaseI/
      Group_83_A1_PhaseI_Report.pdf      <- the technical report
      SUBMISSION_INDEX.txt               <- brief item -> where to find it
      GITHUB_LINK.txt  STREAM_LINK.txt  CONTRIBUTIONS.md  README.md
      requirements.txt  .env.example  pyproject.toml  .gitignore
      src/  tests/  scripts/  data/  evidence/  docs/  report/

Excluded: .env (secrets), caches, the local memory DB, the regenerable vector index, the intermediate report HTML.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G = json.loads((ROOT / "report/group.json").read_text())
NAME = f"Group_{G['group_id']}_A1_PhaseI"
PDF = ROOT / "report" / f"{NAME}_Report.pdf"
INCLUDE = ["README.md", "CONTRIBUTIONS.md", "STREAM_LINK.txt", "requirements.txt", ".env.example", "pyproject.toml",
           ".gitignore", "src", "tests", "scripts", "data", "evidence", "docs", "report"]
EXCLUDE_PARTS = {"__pycache__", ".pytest_cache", "index", ".DS_Store", "egg-info"}
EXCLUDE_FILES = {".env", "memory.sqlite3", f"{NAME}_Report.html"}

INDEX = f"""Group {G['group_id']} - {G['course']}
{G['assignment']}
Project {G['project_no']}: {G['project_title']}

Members: {'; '.join(f"{m['name']} ({m['id']})" for m in G['members'])}

Where to find each required item
--------------------------------
Technical report (PDF) ............. {NAME}_Report.pdf  (also report/)
GitHub repository + tag ............ GITHUB_LINK.txt
Microsoft Stream video ............. STREAM_LINK.txt
Contribution matrix ................ CONTRIBUTIONS.md  and report section 8
Source code ........................ src/advisor/  (memory/ = L5, retrieval/ = L6, generation/, orchestrator.py = L1-L3)
Executed scenario transcripts ...... evidence/transcripts/UC1.txt ... UC6.txt
Test results (14 documented tests) . evidence/test_results.md / .json, traces in evidence/logs/
Automated tests (pytest) ........... tests/  and evidence/pytest_output.txt
Experiments (E1-E4) ................ evidence/experiments/results.md
Architecture diagrams .............. docs/architecture.svg, docs/components.svg
Technical challenges ............... docs/CHALLENGES.md
Reproduction instructions .......... README.md  (requirements.txt, .env.example)
"""


def placeholders() -> list[str]:
    issues = []
    if "TO FILL" in G["github_url"]:
        issues.append("report/group.json: github_url")
    if "TO FILL" in G["stream_url"] or "TO FILL" in (ROOT / "STREAM_LINK.txt").read_text():
        issues.append("Stream link (report/group.json stream_url + STREAM_LINK.txt)")
    if any("mm:ss" in m["video_segment"] for m in G["members"]):
        issues.append("video timestamps (report/group.json video_segment)")
    if any(not m["git_author"] for m in G["members"]):
        issues.append("git_author per member in report/group.json (fills commit ids in the report)")
    undeclared = [m["name"] for m in G["members"] if not (m.get("ai_declaration") and m.get("signature"))]
    if undeclared:
        issues.append(f"individual AI-use declaration + signature (report/group.json ai_declaration, signature, "
                      f"signed_on): {', '.join(undeclared)}")
    if "_fill_" in (ROOT / "CONTRIBUTIONS.md").read_text():
        issues.append("CONTRIBUTIONS.md: commit ids / video timestamps")
    return issues


def stale_report() -> list[str]:
    """Evidence files newer than the PDF mean the report was not rebuilt after the last run."""
    newer = [f for f in (ROOT / "evidence").rglob("*") if f.is_file() and f.stat().st_mtime > PDF.stat().st_mtime]
    return [str(f.relative_to(ROOT)) for f in newer[:5]]


def collect() -> list[tuple[Path, str]]:
    entries = [(PDF, f"{NAME}/{PDF.name}")]                      # report at the top of the submission folder
    for item in INCLUDE:
        p = ROOT / item
        if not p.exists():
            sys.exit(f"missing: {item}")
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())):
            rel = f.relative_to(ROOT)
            if any(part in EXCLUDE_PARTS or part.endswith(".egg-info") for part in rel.parts) or f.name in EXCLUDE_FILES:
                continue
            entries.append((f, f"{NAME}/{rel.as_posix()}"))
    return entries


def main() -> None:
    draft = "--allow-placeholders" in sys.argv
    todo = placeholders()
    if todo and not draft:
        print("Not packaging - fill these first (or pass --allow-placeholders for a draft):")
        for t in todo:
            print("  -", t)
        sys.exit(1)
    if not PDF.exists():
        sys.exit("report PDF missing - run: python scripts/build_evidence.py")
    stale = stale_report()
    if stale:
        print("WARNING: evidence is newer than the report PDF - rebuild with python report/build_report.py:", stale)

    out = ROOT.parent / f"{NAME}{'_DRAFT' if todo else ''}.zip"
    entries = collect()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)
        z.writestr(f"{NAME}/GITHUB_LINK.txt", f"{G['github_url']}\nTag: assignment-1\n")
        z.writestr(f"{NAME}/SUBMISSION_INDEX.txt", INDEX)

    # verify what was written
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert z.testzip() is None, "corrupt entry in zip"
    tops = {n.split("/")[0] for n in names}
    assert tops == {NAME}, f"zip must contain exactly one top-level folder, found {tops}"
    assert f"{NAME}/{PDF.name}" in names and f"{NAME}/report/{PDF.name}" in names
    assert not any(n.endswith("/.env") for n in names), ".env must never be packaged"
    print(f"{out}\n  {len(names)} files, {out.stat().st_size / 1024:.0f} KB, single folder '{NAME}/', report at its root"
          + ("\n  DRAFT - placeholders remain: " + "; ".join(todo) if todo else ""))


if __name__ == "__main__":
    main()
