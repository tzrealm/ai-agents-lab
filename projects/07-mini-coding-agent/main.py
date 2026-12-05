"""Entry point. Runs the offline demo by default (no API key needed).

    uv run python main.py                      # scripted fake model
    AGENT_PROVIDER=anthropic uv run python main.py   # real model (needs ANTHROPIC_API_KEY)
"""

from __future__ import annotations

import os
import sys

from demo import run_demo


def main() -> None:
    provider = os.environ.get("AGENT_PROVIDER", "fake").lower()
    llm = None
    if provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("AGENT_PROVIDER=anthropic requires ANTHROPIC_API_KEY to be set.")
        from llm import AnthropicLLM

        llm = AnthropicLLM()
        print(f"Using the Anthropic API with model {llm.model}\n")
    elif provider != "fake":
        sys.exit(f"Unknown AGENT_PROVIDER: {provider!r} (use 'fake' or 'anthropic')")
    run_demo(llm)


if __name__ == "__main__":
    main()
