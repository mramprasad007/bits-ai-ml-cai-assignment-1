"""One command to regenerate ALL evidence and the report from a clean state.

    python scripts/build_evidence.py

1. pytest                        -> evidence/pytest_output.txt
2. scripts/run_scenarios.py      -> evidence/transcripts/UC1..UC6.txt, evidence/logs/scenario_traces.jsonl
3. scripts/run_test_plan.py      -> evidence/test_results.{json,md}, evidence/logs/test_traces.jsonl
4. scripts/experiments.py        -> evidence/experiments/results.{json,md}
5. report/diagrams.py            -> docs/architecture.svg, docs/components.svg
6. report/build_report.py        -> report/Group_83_A1_PhaseI_Report.pdf

The OFFICIAL evidence is generated with the LLM switched off (deterministic template generator), so every answer in
the transcripts is correct by construction. The local LLM is exercised separately:

    python scripts/build_evidence.py --llm-run     # needs `ollama serve` + .env (see README)

which re-runs the six scenarios and the test plan with the LLM into evidence/llm_run/ and writes
evidence/llm_run/SUMMARY.md, then rebuilds the report. Manual review notes live in evidence/llm_run/review.json.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "TOKENIZERS_PARALLELISM": "false", "PYTHONWARNINGS": "ignore"}


def step(title, cmd, capture_to=None):
    print(f"==> {title}", flush=True)
    r = subprocess.run(cmd, cwd=ROOT, env=ENV, capture_output=True, text=True)
    if capture_to:
        Path(capture_to).write_text(r.stdout + r.stderr)
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    print(f"    exit {r.returncode}: {tail}")
    if r.returncode != 0 and not capture_to:
        print(r.stderr[-2000:])
        sys.exit(r.returncode)


if __name__ == "__main__":
    py = sys.executable
    (ROOT / "evidence").mkdir(exist_ok=True)
    if "--llm-run" in sys.argv:
        import urllib.request
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=3)
        except Exception:
            sys.exit("Ollama is not reachable on localhost:11434 - start it with: ollama serve")
        ENV.update({"EVIDENCE_DIR": str(ROOT / "evidence/llm_run")})
        step("scenarios with local LLM", [py, "scripts/run_scenarios.py"])
        step("test plan with local LLM", [py, "scripts/run_test_plan.py"])
        step("summary", [py, "scripts/summarize_llm_run.py"])
        ENV.pop("EVIDENCE_DIR")
        step("report", [py, "report/build_report.py"])
        sys.exit(0)
    ENV["LLM_API_KEY"] = ""          # official evidence: LLM off (an existing env var wins over .env)
    step("pytest", [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-W", "ignore"], ROOT / "evidence/pytest_output.txt")
    step("scenarios (real CLI)", [py, "scripts/run_scenarios.py"])
    step("test plan", [py, "scripts/run_test_plan.py"])
    step("experiments", [py, "scripts/experiments.py"])
    step("diagrams", [py, "report/diagrams.py"])
    step("report", [py, "report/build_report.py"])
