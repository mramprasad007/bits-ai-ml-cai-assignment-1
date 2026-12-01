"""Command-line chat interface.

    python -m advisor.cli --session alice            # interactive
    python -m advisor.cli --session alice --trace    # also print the per-turn trace line (evidence mode)
    python -m advisor.cli --session alice < inputs.txt   # scripted run (one user message per line)

Commands: /memory  /reset  /help  /quit

Owner: Ram Prasad M (2025aa05720)
"""

from __future__ import annotations

import argparse
import logging
import sys

from advisor.config import get_settings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Banking Product Information Advisor (CLI)")
    ap.add_argument("--session", default="default", help="session id; reuse it to continue with remembered criteria")
    ap.add_argument("--trace", action="store_true", help="print intent/action/memory/validation trace after each reply")
    ap.add_argument("--no-llm", action="store_true", help="force the deterministic template generator")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.WARNING)
    settings = get_settings()
    if args.no_llm:
        settings.llm_api_key = None

    from advisor.orchestrator import Advisor  # heavy import after arg parsing
    print("Loading catalogue, embedding model and memory ...", flush=True)
    bot = Advisor(settings)
    gen = f"LLM {settings.llm_provider}:{settings.resolved_model}" if bot.llm.enabled else "template generator (no LLM key)"
    print(f"Banking Product Information Advisor | session '{args.session}' | {len(bot.products)} products, "
          f"{bot.index.index.ntotal} chunks | {gen} | ready in {bot.startup_ms:.0f} ms")
    print("Type /help for examples, /quit to exit.\n")

    interactive = sys.stdin.isatty()
    while True:
        try:
            line = input("You: ") if interactive else sys.stdin.readline()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not interactive:
            if line == "":
                break
            line = line.rstrip("\n")
            print(f"You: {line}")
        if line.strip().lower() in ("/quit", "/exit", "quit", "exit"):
            break
        resp = bot.chat(args.session, line)
        print(f"Advisor: {resp.text}")
        if args.trace:
            print(resp.trace_line())
        print()
    print("Session saved. Bye!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
