#!/usr/bin/env python3
"""
Harkness v2.2 — Multi-Agent Socratic Investment Diligence

Usage:
    python main.py                                  # Interactive (picks agent pack)
    python main.py --pack quick                     # Quick: 4 agents
    python main.py --pack core                      # Core: 7 agents (default)
    python main.py --pack full                      # Full: all 10 agents
"""

import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agents.debate import run_debate
from agents.personas import AGENT_PROFILES

PACKS = {
    "core": [
        "The Strategic VC", "The Skeptical CFO", "The Technical Lead",
        "The Operator", "The Deal Historian",
        "The Dialectician", "The Structurer",
    ],
    "quick": [
        "The Strategic VC", "The Skeptical CFO",
        "The Dialectician", "The Structurer",
    ],
    "full": [p["name"] for p in AGENT_PROFILES],
}


def main():
    parser = argparse.ArgumentParser(description="Harkness v2.2 — Investment Diligence Roundtable")
    parser.add_argument("question", nargs="?", default=None, help="Debate question")
    parser.add_argument("data_path", nargs="?", default=None, help="Path to deal documents")
    parser.add_argument("--pack", choices=["quick", "core", "full"], default=None,
                        help="Agent pack: quick (4), core (7), full (10)")
    parser.add_argument("--no-longform", action="store_true",
                        help="Skip the Long-Form Diligence Memo (the heaviest output: 3 extra synthesis passes)")
    args = parser.parse_args()

    selected = PACKS.get(args.pack) if args.pack else None
    run_debate(question=args.question, data_path=args.data_path, selected_agents=selected,
               longform=not args.no_longform)


if __name__ == "__main__":
    main()
