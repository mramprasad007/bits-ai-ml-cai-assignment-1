"""Create the single LMS ZIP: ../Group_83_A1_PhaseI.zip

    python scripts/package_submission.py

Layout (suggested package in the brief): report/ (PDF), src/, tests/, evidence/, docs/, data/, scripts/, README.md,
requirements.txt, .env.example, CONTRIBUTIONS.md, STREAM_LINK.txt, GITHUB_LINK.txt. Secrets (.env), caches, the local
memory DB and the regenerable vector index are excluded. Refuses to package while placeholders are still unfilled
unless --allow-placeholders is given.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G = json.loads((ROOT / "report/group.json").read_text())
NAME = f"Group_{G['group_id']}_A1_PhaseI"
INCLUDE = ["report", "src", "tests", "evidence", "docs", "data", "scripts", "README.md", "requirements.txt",
           ".env.example", ".gitignore", "pyproject.toml", "CONTRIBUTIONS.md", "STREAM_LINK.txt"]
EXCLUDE_PARTS = {"__pycache__", ".pytest_cache", "index", ".DS_Store"}
EXCLUDE_FILES = {".env", "memory.sqlite3"}


def placeholders() -> list[str]:
    issues = []
    if "TO FILL" in G["github_url"]:
        issues.append("report/group.json github_url")
    if "TO FILL" in G["stream_url"] or "TO FILL" in (ROOT / "STREAM_LINK.txt").read_text():
        issues.append("Stream link (group.json + STREAM_LINK.txt)")
    if any("mm:ss" in m["video_segment"] for m in G["members"]):
        issues.append("video timestamps (group.json video_segment)")
    if any(not m["git_author"] for m in G["members"]):
        issues.append("git_author per member (commit ids)")
    if "_fill_" in (ROOT / "CONTRIBUTIONS.md").read_text():
        issues.append("CONTRIBUTIONS.md commit ids / timestamps")
    return issues


def main() -> None:
    todo = placeholders()
    if todo and "--allow-placeholders" not in sys.argv:
        print("Not packaging - fill these first (or pass --allow-placeholders for a draft):")
        for t in todo:
            print("  -", t)
        sys.exit(1)
    pdf = ROOT / "report" / f"{NAME}_Report.pdf"
    if not pdf.exists():
        sys.exit("report PDF missing - run python scripts/build_evidence.py")
    out = ROOT.parent / f"{NAME}{'_DRAFT' if todo else ''}.zip"
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUDE:
            p = ROOT / item
            files = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file())
            for f in files:
                rel = f.relative_to(ROOT)
                if EXCLUDE_PARTS & set(rel.parts) or f.name in EXCLUDE_FILES:
                    continue
                z.write(f, Path(NAME) / rel)
                n += 1
        z.writestr(f"{NAME}/GITHUB_LINK.txt", f"{G['github_url']}\nTag: assignment-1\n")
    print(f"{out} ({n + 1} files, {out.stat().st_size / 1024:.0f} KB)" + ("  [DRAFT: placeholders remain]" if todo else ""))


if __name__ == "__main__":
    main()
