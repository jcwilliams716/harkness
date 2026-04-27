# agents/debate.py — Harkness v2
# Core debate orchestration engine.
# Key v2 improvements:
# - Pre-extracts structured deal data before agents run
# - Each agent receives ONLY their relevant deal context
# - Agents see prior agents' responses (sequential awareness)
# - Contrarian always runs last with full visibility
# - Meta-grader runs after every round
# - Structured memo output with sectioned analysis

import os
import sys
import json
import time
import anthropic
from datetime import datetime

from agents.personas import AGENT_PROFILES, MEMO_SECTIONS
from agents.feedback_memory import (
    save_feedback,
    format_feedback_for_prompt,
)
from agents.meta_grader import evaluate_round, format_grades_for_display
from utils.extract import extract_deal_data, get_agent_context, save_extraction
from utils.file_loader import load_files_from_directory
from utils.memo_writer import write_memo

client = anthropic.Anthropic()
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ─── Infinite Capital Investment Framework ────────────────────────────────────

INFINITE_FRAMEWORK = """INVESTOR CONTEXT — INFINITE CAPITAL:
Infinite Capital is a VC investor writing checks from $100K to $5M directly, and up to $100M via SPVs from a select group of limited partners. Check size is driven by conviction in asymmetric upside.

POSITION SIZING FRAMEWORK (agents must recommend one):
- LEAD ($25M+ via SPV): Highest conviction. Category-defining opportunity with 100x+ potential. We want board seat and governance.
- PARTICIPATION WITH SPV ($10-25M): High conviction. Strong asymmetric setup but not sole-lead worthy. Co-invest alongside strong lead.
- DIRECT PARTICIPATION ($1-5M): Solid opportunity with clear upside. Good risk/reward but doesn't meet SPV threshold.
- TRACKING CHECK ($100K-500K): We want to build the relationship, get information rights, and have access to future rounds. Not a pass — a strategic foothold.
- PASS: Does not meet our investment criteria. Explain why.

KEY CONVICTION DRIVERS (evaluate each explicitly):
1. Valuation vs. public and private comps (preference for undervalued deals)
2. TAM and zero-to-one potential (zero comps = zero-to-one bet; or large incumbents that can be disrupted)
3. Team quality and execution capability
4. Technical moat and defensibility
5. Macro tailwinds and timing
6. Scalability of business model

EXIT TIMELINE: Target hold period is 5-10 years. If your analysis suggests a faster or slower path to exit, state that with reasoning.

100x ASSESSMENT: Explicitly state whether this is a 100x+ asymmetric opportunity, a 10-30x opportunity, or a more modest return profile. Justify with specific evidence from the deal documents.

{deal_specifics}"""


DEFAULT_PROMPT = """Analyze this opportunity for Infinite Capital. Deliver:
(1) INVEST or PASS recommendation with confidence level 1-10
(2) If INVEST, recommended position size (Lead / SPV Participation / Direct / Tracking) with justification
(3) Assessment of whether this is a 100x+ asymmetric opportunity or a more modest return profile
(4) The single biggest reason this investment could fail
(5) The single biggest reason it could return 100x
(6) Estimated exit timeline and most likely exit path (IPO, M&A, secondary)
Evaluate against all Infinite Capital conviction drivers using the deal documents."""


def collect_deal_specifics() -> str:
    """Collect deal-specific context from the user at runtime."""
    print("\n" + "─" * 60)
    print("DEAL CONTEXT (press ENTER to skip any field)")
    print("─" * 60)

    specifics = []

    val = input("\n  Round details (e.g., 'Series A, raising $10M at $40M pre'):\n  > ").strip()
    if val:
        specifics.append(f"ROUND DETAILS: {val}")

    val = input("\n  Infinite's existing exposure (e.g., '$500K in seed round' or 'none'):\n  > ").strip()
    if val:
        specifics.append(f"INFINITE'S EXISTING EXPOSURE: {val}")
    else:
        specifics.append("INFINITE'S EXISTING EXPOSURE: None — this is a new relationship.")

    val = input("\n  Any co-investors or lead investor known? (e.g., 'Sequoia leading'):\n  > ").strip()
    if val:
        specifics.append(f"CO-INVESTORS / LEAD: {val}")

    val = input("\n  Anything else the agents should know? (e.g., 'founder is repeat', 'competitor just raised'):\n  > ").strip()
    if val:
        specifics.append(f"ADDITIONAL CONTEXT: {val}")

    return "\n".join(specifics) if specifics else "No additional deal specifics provided."


def get_agent_profile(name: str) -> dict:
    """Look up agent profile by name."""
    for p in AGENT_PROFILES:
        if p["name"] == name:
            return p
    return {}


def run_agent(
    profile: dict,
    question: str,
    deal_context: str,
    prior_responses: list[dict],
    raw_doc_snippets: str = "",
    investor_context: str = "",
) -> str:
    """
    Run a single agent's response using Claude API.

    Args:
        profile: Agent profile dict from personas.py
        question: The debate question
        deal_context: Pre-extracted deal data relevant to this agent
        prior_responses: List of dicts with name/response from agents who already spoke
        raw_doc_snippets: Raw document text for direct reference
        investor_context: Infinite Capital framework + deal specifics
    """
    # Build the system message
    system_parts = [profile["system_prompt"]]

    # Inject Infinite Capital framework
    if investor_context:
        system_parts.append(f"\n\n{investor_context}")

    # Inject feedback history
    feedback_str = format_feedback_for_prompt(profile["name"])
    if feedback_str:
        system_parts.append(f"\n\n{feedback_str}")

    system_message = "\n".join(system_parts)

    # Build the user message with deal context and prior responses
    user_parts = [f"DEBATE QUESTION: {question}"]

    user_parts.append(f"\n\nSTRUCTURED DEAL DATA (your focus area):\n{deal_context}")

    if raw_doc_snippets:
        user_parts.append(
            f"\n\nRAW DOCUMENT EXCERPTS (cite by source/page when referencing):\n{raw_doc_snippets[:8000]}"
        )

    if prior_responses:
        user_parts.append("\n\nPRIOR AGENT RESPONSES THIS ROUND:")
        for pr in prior_responses:
            user_parts.append(f"\n--- {pr['name']} ---\n{pr['response']}")
        user_parts.append(
            "\n\nYou have seen the above responses. If you agree with a prior agent, "
            "say so briefly and add NEW analysis. If you disagree, challenge them by name "
            "with specific evidence. Do NOT repeat what others have already covered."
        )

    user_parts.append(
        "\n\nNow provide your analysis following your required output format. "
        "Be specific to THIS deal — generic commentary will be penalized by the meta-grader."
        "\n\nFINALLY — at the end of your response, add a section:\n"
        "**Outstanding Diligence Requests**:\n"
        "List 3-5 specific documents, data points, or questions you would need answered "
        "by the company to complete your analysis. Each request should:\n"
        "- Be specific to YOUR domain (not general questions any agent could ask)\n"
        "- Explain WHY this information is critical to your assessment\n"
        "- Be phrased as a direct ask to the company (e.g., 'Please provide...')\n"
        "Do NOT list items that are already answered in the provided documents."
    )

    user_message = "\n".join(user_parts)

    response = _call_with_retry(
        client=client,
        model="claude-opus-4-20250514",
        max_tokens=2000,
        temperature=profile.get("temperature", 0.3),
        system=system_message,
        messages=[{"role": "user", "content": user_message}],
    )

    return response.content[0].text.strip()


def _call_with_retry(client, max_retries=5, **kwargs):
    """Call the Anthropic API with exponential backoff on rate limits."""
    for attempt in range(max_retries):
        try:
            return client.messages.create(**kwargs)
        except anthropic.RateLimitError as e:
            wait = min(15 * (2 ** attempt), 120)  # 15s, 30s, 60s, 120s
            print(f"    [RATE LIMIT] Waiting {wait}s before retry ({attempt + 1}/{max_retries})...")
            time.sleep(wait)
        except anthropic.APIError as e:
            if "rate_limit" in str(e).lower() or "429" in str(e):
                wait = min(15 * (2 ** attempt), 120)
                print(f"    [RATE LIMIT] Waiting {wait}s before retry ({attempt + 1}/{max_retries})...")
                time.sleep(wait)
            else:
                raise
    raise Exception(f"Failed after {max_retries} retries due to rate limiting")


def run_debate(question: str = None, data_path: str = None, selected_agents: list = None):
    """
    Run a full Harkness debate.

    Args:
        question: The investment question to debate
        data_path: Path to directory containing deal documents
        selected_agents: Optional list of agent names to run (default: core 7)
    """
    if data_path is None:
        data_path = os.path.join(os.path.dirname(__file__), "..", "data")

    # Agent presets
    AGENT_PACKS = {
        "core": [
            "The Strategic VC", "The Skeptical CFO", "The Scientist",
            "The Operator", "The Deal Historian", "The Growth Hacker",
            "The Contrarian",
        ],
        "quick": [
            "The Strategic VC", "The Skeptical CFO", "The Contrarian",
        ],
        "full": [p["name"] for p in AGENT_PROFILES],
    }

    # Step 1: Load documents
    print("\n" + "=" * 60)
    print("HARKNESS v2 — Multi-Agent Investment Diligence")
    print("=" * 60)
    print(f"\nLoading documents from {data_path}...")
    documents = load_files_from_directory(data_path)

    if not documents:
        print("[ERROR] No documents loaded. Place deal docs (PDF, PPTX, DOCX, TXT) in the data/ directory.")
        return

    print(f"\nLoaded {len(documents)} document sections.")

    # Step 2: Extract structured deal data
    print("\nExtracting structured deal data...")
    deal_data = extract_deal_data(documents)
    save_extraction(deal_data)
    company = deal_data.get("company_name", "Unknown Company")
    sector = deal_data.get("sector", "Unknown Sector")
    stage = deal_data.get("stage", "Unknown Stage")
    print(f"Company: {company} | Sector: {sector} | Stage: {stage}")

    # Build raw doc snippet string for direct references
    raw_snippets = "\n\n".join(
        f"[{doc['source']}, p.{doc.get('page', '?')}]: {doc['content'][:500]}"
        for doc in documents[:20]
    )

    # Step 3: Collect deal-specific context from user
    deal_specifics = collect_deal_specifics()
    investor_context = INFINITE_FRAMEWORK.format(deal_specifics=deal_specifics)

    # Step 4: Get question or use default
    if not question:
        print(f"\n{'─' * 60}")
        print("DEFAULT PROMPT (press ENTER to use, or type your own):")
        print(f"{'─' * 60}")
        print(f"\n  {DEFAULT_PROMPT[:200]}...")
        custom = input("\n> ").strip()
        if custom.lower() == "exit":
            return
        question = custom if custom else DEFAULT_PROMPT

    # Step 5: Select agent pack
    if selected_agents is None:
        print(f"\n{'─' * 60}")
        print("AGENT PACK:")
        print(f"{'─' * 60}")
        print(f"  [1] CORE  (7 agents) — VC, CFO, Technical Lead, Operator, Historian, Dialectician, Structurer")
        print(f"  [2] QUICK (4 agents) — VC, CFO, Dialectician, Structurer")
        print(f"  [3] FULL  (10 agents) — all agents")
        pack_choice = input("\n  Select [1/2/3] (default: 1): ").strip()
        if pack_choice == "2":
            selected_agents = [
                "The Strategic VC", "The Skeptical CFO",
                "The Dialectician", "The Structurer",
            ]
        elif pack_choice == "3":
            selected_agents = [p["name"] for p in AGENT_PROFILES]
        else:
            selected_agents = [
                "The Strategic VC", "The Skeptical CFO", "The Technical Lead",
                "The Operator", "The Deal Historian",
                "The Dialectician", "The Structurer",
            ]

    print(f"\n  Running {len(selected_agents)} agents: {', '.join(selected_agents)}")

    round_num = 1
    while True:
        print(f"\n{'=' * 60}")
        print(f"ROUND {round_num}: {question[:80]}...")
        print(f"{'=' * 60}")

        round_responses = []

        # Run agents in order: analysts first, then Dialectician, then Structurer last
        # (Dialectician needs to see all analyses; Structurer needs to see everything including Dialectician)
        last_agents = ["The Dialectician", "The Structurer"]
        ordered = [p for p in AGENT_PROFILES if p["name"] in selected_agents and p["name"] not in last_agents]
        for name in last_agents:
            match = [p for p in AGENT_PROFILES if p["name"] == name and p["name"] in selected_agents]
            ordered.extend(match)

        for i, profile in enumerate(ordered):
            print(f"\n  [{i+1}/{len(ordered)}] [{profile['name']}] Analyzing...")

            # Get agent-specific deal context using extraction mandate keywords
            focus_keys = [kw.split()[0].lower() for kw in profile.get("extraction_mandate", [])]
            agent_context = get_agent_context(deal_data, focus_keys)

            try:
                response_text = run_agent(
                    profile=profile,
                    question=question,
                    deal_context=agent_context,
                    prior_responses=round_responses,
                    raw_doc_snippets=raw_snippets,
                    investor_context=investor_context,
                )
            except Exception as e:
                response_text = f"[ERROR] Agent failed: {str(e)}"

            print(f"\n  --- {profile['name']} ({profile['role']}) ---")
            print(f"  {response_text[:300]}..." if len(response_text) > 300 else f"  {response_text}")

            round_responses.append({
                "name": profile["name"],
                "role": profile["role"],
                "response": response_text,
            })

            # Pause between agents to avoid rate limits
            if i < len(ordered) - 1:
                print("    [Pacing: 5s cooldown...]")
                time.sleep(5)

        # Step 4: Meta-grader evaluation
        print("\n\nMeta-Agent is evaluating the round...")
        grades = evaluate_round(question, round_responses, deal_data)
        grades_display = format_grades_for_display(grades)
        print(grades_display)

        # Step 5: Collect optional user feedback
        print("\nProvide feedback per agent (press ENTER to skip):")
        for r in round_responses:
            fb = input(f"  {r['name']} feedback: ").strip()
            if fb:
                # Get meta-grader's score for this agent as default
                meta_score = 5
                for ag in grades.get("agent_grades", []):
                    if ag["agent"] == r["name"]:
                        meta_score = ag.get("overall", 5)
                        break

                score_input = input(f"  {r['name']} score (1-10, default={meta_score}): ").strip()
                try:
                    score = int(score_input) if score_input else meta_score
                    score = max(1, min(10, score))
                except ValueError:
                    score = meta_score

                save_feedback(r["name"], question, fb, score, round_num)
                print(f"  Feedback saved for {r['name']}.")

        # Step 6: Generate memo
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        memo_path = write_memo(
            question=question,
            company=company,
            sector=sector,
            stage=stage,
            round_num=round_num,
            responses=round_responses,
            grades=grades,
            output_dir=OUTPUT_DIR,
            timestamp=timestamp,
        )
        print(f"\nMemo saved to {memo_path}")

        # Step 7: Continue or exit
        next_input = input(
            "\nEnter a follow-up question, type 'exit' to stop, or press ENTER to run another round.\n> "
        ).strip()

        if next_input.lower() == "exit":
            print("\nHarkness session complete.")
            break
        elif next_input:
            question = next_input

        round_num += 1


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else None
    data = sys.argv[2] if len(sys.argv) > 2 else None
    run_debate(question=q, data_path=data)
