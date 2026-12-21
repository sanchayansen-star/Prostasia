"""Run the Prostasia agents from the command line.

  uv run -m agent                 work every waiting case, urgent first
  uv run -m agent --cap 5         work at most five cases
  uv run -m agent CASE-0007       work one case
"""

from __future__ import annotations

import argparse

from agent import llm, orchestrator
from backend.store import get_store


def main() -> None:
    parser = argparse.ArgumentParser(prog="agent")
    parser.add_argument("case_id", nargs="?")
    parser.add_argument("--cap", type=int, default=None)
    args = parser.parse_args()
    store = get_store()
    print(f"Provider: {llm.provider()}  Model: {llm.model_name()}")
    if args.case_id:
        print(orchestrator.work_case(store, args.case_id))
    else:
        print(orchestrator.run_queue(store, cap=args.cap).text())
    u = llm.USAGE
    print(f"Model calls {u.calls}, tokens in {u.input_tokens:,} out {u.output_tokens:,}, "
          f"cost ${u.cost_usd:.4f}")


if __name__ == "__main__":
    main()
