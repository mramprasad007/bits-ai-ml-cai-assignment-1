"""Execute the six use cases through the REAL command-line application and save unedited transcripts.

    python scripts/run_scenarios.py

Every run starts `python -m advisor.cli --session <UCx> --trace` as a separate process and pipes the user turns
into stdin; stdout is written byte-for-byte to evidence/transcripts/<UCx>.txt (a small header with the command and
timestamp is prepended and clearly separated). Memory and traces go to evidence/runtime/ and evidence/logs/.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scenarios import USE_CASES  # noqa: E402

EVIDENCE = Path(os.getenv("EVIDENCE_DIR", str(ROOT / "evidence")))   # evidence/ or evidence/llm_run/
OUT = EVIDENCE / "transcripts"
RUNTIME = EVIDENCE / "runtime"
LOGS = EVIDENCE / "logs"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    db, trace = RUNTIME / "scenario_memory.sqlite3", LOGS / "scenario_traces.jsonl"
    for f in (db, trace):
        f.unlink(missing_ok=True)
    env = {**os.environ, "MEMORY_DB": str(db), "TRACE_PATH": str(trace), "PYTHONPATH": str(ROOT / "src"),
           "TOKENIZERS_PARALLELISM": "false", "PYTHONWARNINGS": "ignore"}
    for uc in USE_CASES:
        parts = []
        for i, turns in enumerate(uc["runs"], 1):
            cmd = [sys.executable, "-m", "advisor.cli", "--session", uc["id"], "--trace"]
            proc = subprocess.run(cmd, input="\n".join(turns) + "\n", capture_output=True, text=True, env=env,
                                  cwd=ROOT, timeout=600)
            header = (f"#### {uc['id']} run {i}/{len(uc['runs'])} | {datetime.now().isoformat(timespec='seconds')} | "
                      f"$ {' '.join(['python'] + cmd[1:])} | exit code {proc.returncode}\n")
            parts.append(header + proc.stdout)
            if proc.returncode != 0:
                parts.append("#### stderr\n" + proc.stderr[-3000:])
        (OUT / f"{uc['id']}.txt").write_text("\n".join(parts), encoding="utf-8")
        print(f"{uc['id']}: {sum(len(r) for r in uc['runs'])} turns -> {OUT / (uc['id'] + '.txt')}")


if __name__ == "__main__":
    main()
