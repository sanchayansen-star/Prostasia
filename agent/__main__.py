"""Run the Prostasia agents from the command line.

On main the agents don't exist yet: they arrive with the pilot (Week 1 Day 4, docs/SPEC.md).
"""

from __future__ import annotations

import os

from dotenv import load_dotenv


def main() -> None:
    load_dotenv(override=True)
    provider = os.getenv("PROSTASIA_PROVIDER", "stub")
    print(f"Provider: {provider}")
    print("No agents yet. Build the pilot from docs/SPEC.md (Week 1 Day 4), or `git checkout week1day7-end`.")


if __name__ == "__main__":
    main()
