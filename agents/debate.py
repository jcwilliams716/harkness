# agents/debate.py — Harkness v2.3
# Core debate orchestration engine.
#
# v2.3 — Independent-then-debate restructure:
#   Phase 1  Independent positions (blind). Each analyst forms its view WITHOUT
#            seeing the others, with a deep single-pass mandate. Kills echoing and
#            removes the quadratic context growth of the old sequential loop.
#   Phase 2  Crux debate (one call). A moderator pass finds the genuine
#            decision-moving disagreements, argues each side, and resolves them.
#            Replaces running a second full roundtable.
#   Phase 3  Adversary + structure. The Dialectician runs once against the
#            provisional consensus; the Structurer runs once on the resolved picture.
#   Phase 4  Memo Author synthesizes, resolving each crux explicitly.
#
# v2.2 carryover:
#   - Intake folder detection (new docs between rounds)
#   - Diligence state management (memory across rounds)
#   - Checkpoint / resume (now phase-aware)
#   - Question bank generation integrated into meta-grader
#   - Meta-grader as Memo Author (single-voice IC memo)

import os
import sys
import json
import time
import shutil
import anthropic
from datetime import datetime
from typing import Optional

from agents.personas import AGENT_PROFILES, MEMO_SECTIONS
from agents.feedback_memory import save_feedback, format_feedback_for_prompt
from agents.meta_grader import (
    evaluate_round, format_grades_for_display, run_crux_debate,
)
from utils.extract import extract_deal_data, get_agent_context, save_extraction
from utils.file_loader import load_files_from_directory
from utils.memo_writer import write_memo
from utils.diligence_state import (
    load_state, save_state, register_documents,
    check_intake, move_intake_to_data,
    add_questions, record_conviction,
    record_thesis_evolution, advance_round,
    get_prior_context, get_unanswered_questions,
    get_delta_summary,
)

client = anthropic.Anthropic()
OUTPUT_DIR = "output"
CHECKPOINT_DIR = "checkpoints"
INTAKE_DIR = "intake"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(CHECKPOINT_DIR, exist_ok=True)
os.makedirs(INTAKE_DIR, exist_ok=True)

# Agents that depend on the group view rather than forming an independent
# position. They run in the debate phase, never the blind phase.
DEBATE_AGENTS = ["The Dialectician", "The Structurer"]

# How many genuine cruxes the moderator may surface per round. Tunable.
MAX_CRUXES = 3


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
2. TAM and zero-to-one potential
3. Team quality and execution capability
4. Technical moat and defensibility
5. Macro tailwinds and timing
6. Scalability of business model

EXIT TIMELINE: Target hold period is 5-10 years.

100x ASSESSMENT: Explicitly state whether this is a 100x+, 10-30x, or more modest return profile.

{deal_specifics}"""


DEFAULT_PROMPT = """Analyze this opportunity for Infinite Capital. Deliver:
(1) INVEST or PASS recommendation with confidence level 1-10
(2) If INVEST, recommended position size with justification
(3) Assessment of return profile (100x+ / 10-30x / modest)
(4) The single biggest reason this investment could fail
(5) The single biggest reason it could return 100x
(6) Estimated exit timeline and most likely exit path
Evaluate against all Infinite Capital conviction drivers using the deal documents."""


# ─── Checkpoint helpers (phase-aware) ─────────────────────────────────────────

def _checkpoint_path(company: str, round_num: int) -> str:
    safe = company.replace(" ", "_").replace("/", "_")
    return os.path.join(CHECKPOINT_DIR, f"{safe}_round{round_num}.json")


def save_checkpoint(company, round_num, payload: dict):
    """Persist whatever stage the round has reached. payload carries stage,
    positions, crux_debate, dialectic, structure, plus the static round context."""
    payload = dict(payload)
    payload["company"] = company
    payload["round_num"] = round_num
    payload["saved_at"] = datetime.now().isoformat()
    with open(_checkpoint_path(company, round_num), "w") as f:
        json.dump(payload, f, indent=2)


def load_checkpoint(company, round_num):
    path = _checkpoint_path(company, round_num)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def clear_checkpoint(company, round_num):
    path = _checkpoint_path(company, round_num)
    if os.path.exists(path):
        os.remove(path)


# ─── Agent runner ─────────────────────────────────────────────────────────────

def run_agent(profile, question, deal_context, prior_responses=None,
              raw_doc_snippets="", investor_context="", prior_diligence_context="",
              mode="independent", debate_context="", max_tokens=2000):
    """
    mode="independent"  Blind. No peer responses. Deep single-pass mandate. Ends
                        with the agent's TOP 5 mandatory questions for the bank.
    mode="consensus"    Sees the independent positions (prior_responses) plus the
                        provisional consensus / resolved cruxes (debate_context).
                        Used for the Dialectician and Structurer.
    """
    system_parts = [profile["system_prompt"]]
    if investor_context:
        system_parts.append(f"\n\n{investor_context}")
    feedback_str = format_feedback_for_prompt(profile["name"])
    if feedback_str:
        system_parts.append(f"\n\n{feedback_str}")
    system_message = "\n".join(system_parts)

    user_parts = [f"DEBATE QUESTION: {question}"]
    user_parts.append(f"\n\nSTRUCTURED DEAL DATA (your focus area):\n{deal_context}")
    if raw_doc_snippets:
        user_parts.append(f"\n\nRAW DOCUMENT EXCERPTS:\n{raw_doc_snippets[:8000]}")
    if prior_diligence_context:
        user_parts.append(prior_diligence_context)

    if mode == "consensus":
        if prior_responses:
            user_parts.append("\n\nINDEPENDENT ANALYST POSITIONS (formed without seeing each other):")
            for pr in prior_responses:
                user_parts.append(f"\n--- {pr['name']} ---\n{pr['response']}")
        if debate_context:
            user_parts.append(f"\n\n{debate_context}")
        user_parts.append(
            "\n\nNow perform your role exactly as your instructions define it. Engage the "
            "positions and the resolved debate above by name, with specific evidence from THIS deal. "
            "Do not restate the group's analysis — add the view only you are here to provide."
        )
    else:  # independent
        user_parts.append(
            "\n\nProvide your INDEPENDENT analysis. You are forming your view WITHOUT seeing the "
            "other analysts, and you get a SINGLE pass — so be exhaustive within your lane. Cover "
            "every item in your extraction mandate, fully answer the diligence questions you own, "
            "quantify wherever the documents allow, and explicitly flag what is missing from the "
            "data room. Be specific to THIS deal. Do not hedge or defer to a later round.\n\n"
            "FINALLY — end your response with:\n"
            "**TOP 5 MANDATORY QUESTIONS**:\n"
            "The 5 most important unanswered questions that would change your assessment.\n"
            "Must be specific to YOUR domain, not already answered in the documents.\n"
            "Format: [PRIORITY X] Question | Why this is gating for my analysis"
        )

    user_message = "\n".join(user_parts)
    response = _call_with_retry(
        client=client,
        model="claude-opus-4-6",
        max_tokens=max_tokens,
        temperature=profile.get("temperature", 0.3),
        system=system_message,
        messages=[{"role": "user", "content": user_message}],
    )
    return response.content[0].text.strip()


def _call_with_retry(client, max_retries=5, **kwargs):
    for attempt in range(max_retries):
        try:
            return client.messages.create(**kwargs)
        except (anthropic.RateLimitError, anthropic.APIError) as e:
            if "rate_limit" in str(e).lower() or "429" in str(e) or isinstance(e, anthropic.RateLimitError):
                wait = min(15 * (2 ** attempt), 120)
                print(f"    [RATE LIMIT] Waiting {wait}s ({attempt+1}/{max_retries})...")
                time.sleep(wait)
            else:
                raise
    raise Exception(f"Failed after {max_retries} retries")


def self_edit_response(profile: dict, full_response: str) -> str:
    """
    Ask each agent to distill its own full analysis into a 400-500 word executive cut.
    The agent decides what matters most — preserving quality while keeping
    meta-grader input within token budget. Full response stored for longform memo.
    """
    prompt = (
        "You just wrote the following investment analysis:\n\n"
        f"{full_response}\n\n"
        "---\n\n"
        "Now produce a sharp EXECUTIVE CUT for the investment committee. "
        "Target 400-500 words. This is a distillation, not a summary. "
        "Keep only insights that are specific, data-driven, and decision-relevant. "
        "Cut generic commentary, hedging, and anything that does not change the INVEST/PASS verdict. "
        "Preserve: your recommendation, key numbers, the single most important risk, "
        "the single most important upside, and your top 3 mandatory diligence questions. "
        "Write in clean institutional prose. No bullet soup."
    )
    try:
        response = _call_with_retry(
            client=client,
            model="claude-opus-4-6",
            max_tokens=700,
            temperature=0.2,
            system=profile["system_prompt"],
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()
    except Exception as e:
        print(f"      [WARN] Self-edit failed for {profile['name']}: {e}. Using truncation.")
        return full_response[:2500]


def collect_deal_specifics() -> str:
    # Non-interactive — all context extracted from data room documents.
    return "Extract all deal context from the data room documents provided."


# ─── Debate context formatting ────────────────────────────────────────────────

def _format_consensus_brief(crux_debate: dict) -> str:
    """Short brief of the provisional consensus + open cruxes, fed to the
    Dialectician and Structurer so they engage the actual disagreements."""
    pc = crux_debate.get("provisional_consensus", {})
    lines = [
        "PROVISIONAL CONSENSUS (from independent positions, pre-debate):",
        f"  {pc.get('direction', '?')} @ {pc.get('confidence', '?')}/10 — {pc.get('one_line', '')}",
    ]
    cruxes = crux_debate.get("cruxes", [])
    if cruxes:
        lines.append("\nLIVE CRUXES UNDER DEBATE:")
        for c in cruxes:
            lines.append(f"  [{c.get('id','?')}] {c.get('question','')}")
            a = c.get("side_a", {}); b = c.get("side_b", {})
            lines.append(f"      A ({', '.join(a.get('agents', []))}): {a.get('claim','')}")
            lines.append(f"      B ({', '.join(b.get('agents', []))}): {b.get('claim','')}")
    return "\n".join(lines)


def _build_debate_context(crux_debate: dict, dialectic: str, structure: str) -> str:
    """Full debate transcript handed to the Memo Author. The memo must resolve
    each crux rather than average opinions."""
    pc = crux_debate.get("provisional_consensus", {})
    lines = [
        "=== ROUNDTABLE DEBATE (resolve these explicitly in the memo) ===",
        "",
        f"PROVISIONAL CONSENSUS (pre-debate): {pc.get('direction','?')} @ "
        f"{pc.get('confidence','?')}/10 — {pc.get('one_line','')}",
        "",
        "LIVE CRUXES (genuine disagreements, argued and resolved):",
    ]
    cruxes = crux_debate.get("cruxes", [])
    if not cruxes:
        lines.append("  None surfaced — independent positions did not materially conflict.")
    for c in cruxes:
        a = c.get("side_a", {}); b = c.get("side_b", {})
        lines.append(f"\n[{c.get('id','?')}] {c.get('question','')}")
        lines.append(f"  Why it matters: {c.get('why_it_matters','')}")
        lines.append(f"  {', '.join(a.get('agents', []))} argue: {a.get('claim','')}")
        if a.get("steelman"):
            lines.append(f"      strongest form: {a.get('steelman')}")
        lines.append(f"  {', '.join(b.get('agents', []))} argue: {b.get('claim','')}")
        if b.get("steelman"):
            lines.append(f"      strongest form: {b.get('steelman')}")
        lines.append(f"  RESOLUTION: {c.get('resolution','')}")
    if dialectic:
        lines.append("\nADVERSARIAL STRESS TEST — The Dialectician (argues against consensus):")
        lines.append(dialectic)
    if structure:
        lines.append("\nDEAL STRUCTURE — The Structurer:")
        lines.append(structure)
    return "\n".join(lines)


# ─── Main orchestrator ────────────────────────────────────────────────────────

def run_debate(question=None, data_path=None, selected_agents=None, longform=True):
    if data_path is None:
        data_path = os.path.join(os.path.dirname(__file__), "..", "data")

    AGENT_PACKS = {
        "full":  [p["name"] for p in AGENT_PROFILES],
        "core":  [p["name"] for p in AGENT_PROFILES],  # all 6 — roster is already lean
        "quick": ["The Investment Partner", "The Financial Investigator",
                  "The Dialectician", "The Structurer"],
    }

    print("\n" + "=" * 60)
    print("HARKNESS v2.3 — Multi-Agent Investment Diligence")
    print("=" * 60)

    # Load documents
    print(f"\nLoading documents from {data_path}...")
    documents = load_files_from_directory(data_path)
    if not documents:
        print("[ERROR] No documents found in data/ directory.")
        return
    print(f"Loaded {len(documents)} document sections.")

    # Extract deal data
    print("\nExtracting structured deal data...")
    deal_data = extract_deal_data(documents)
    save_extraction(deal_data)
    company = deal_data.get("company_name", "Unknown Company")
    sector  = deal_data.get("sector", "Unknown Sector")
    stage   = deal_data.get("stage", "Unknown Stage")
    print(f"Company: {company} | Sector: {sector} | Stage: {stage}")

    # Load diligence state
    company_output_dir = os.path.join(OUTPUT_DIR, company.replace(" ", "_"))
    os.makedirs(company_output_dir, exist_ok=True)
    state = load_state(OUTPUT_DIR, company)
    round_num = state["current_round"]

    # Check intake folder
    company_intake_files = check_intake(INTAKE_DIR, company)
    if company_intake_files:
        print(f"\n  [INTAKE] {len(company_intake_files)} new document(s) found:")
        for f in company_intake_files:
            print(f"    - {os.path.basename(f)}")
        if True:  # auto-move intake files
            move_intake_to_data(company_intake_files, data_path)
            documents = load_files_from_directory(data_path)
            print(f"  Documents reloaded: {len(documents)} sections.")
            if state["conviction_history"]:
                advance_round(state)
                round_num = state["current_round"]
                print(f"  Starting Round {round_num}.")

    new_docs = register_documents(state, data_path)
    if new_docs:
        print(f"  Registered {len(new_docs)} new document(s) in state.")

    prior_diligence_context = get_prior_context(state)

    raw_snippets = "\n\n".join(
        f"[{doc['source']}, p.{doc.get('page', '?')}]: {doc['content'][:500]}"
        for doc in documents[:20]
    )

    deal_specifics = collect_deal_specifics()
    investor_context = INFINITE_FRAMEWORK.format(deal_specifics=deal_specifics)

    if not question:
        question = DEFAULT_PROMPT

    if selected_agents is None:
        selected_agents = AGENT_PACKS["core"]

    # Split the roster: independent analysts vs. debate-phase agents.
    independent_profiles = [p for p in AGENT_PROFILES
                            if p["name"] in selected_agents and p["name"] not in DEBATE_AGENTS]
    dialectician_profile = next((p for p in AGENT_PROFILES
                                 if p["name"] == "The Dialectician" and p["name"] in selected_agents), None)
    structurer_profile = next((p for p in AGENT_PROFILES
                               if p["name"] == "The Structurer" and p["name"] in selected_agents), None)

    print(f"\n  Running {len(selected_agents)} agents: {', '.join(selected_agents)}")
    print(f"  Independent: {len(independent_profiles)} | "
          f"Debate phase: {', '.join(n for n in DEBATE_AGENTS if n in selected_agents) or 'none'}")
    print(f"  Round {round_num}.")

    while True:
        print(f"\n{'='*60}\nROUND {round_num}: {question[:80]}...\n{'='*60}")

        # Round-local state (restored from checkpoint if resuming)
        positions = []
        crux_debate = {}
        dialectic = ""
        structure = ""
        phase = "phase1"

        checkpoint = load_checkpoint(company, round_num)
        if checkpoint:
            done = [r["name"] for r in checkpoint.get("positions", [])]
            print(f"\n  [CHECKPOINT] phase={checkpoint.get('phase','phase1')}, "
                  f"{len(done)} independent positions done: {', '.join(done) or 'none'}")
            if True:  # auto-resume checkpoint
                positions    = checkpoint.get("positions", [])
                crux_debate  = checkpoint.get("crux_debate", {})
                dialectic    = checkpoint.get("dialectic", "")
                structure    = checkpoint.get("structure", "")
                phase        = checkpoint.get("phase", "phase1")
                question     = checkpoint.get("question", question)
                print(f"  Resuming at phase '{phase}'.")
            else:
                clear_checkpoint(company, round_num)

        def _save(stg):
            save_checkpoint(company, round_num, {
                "question": question, "deal_data": deal_data,
                "deal_specifics": deal_specifics, "selected_agents": selected_agents,
                "phase": stg, "positions": positions, "crux_debate": crux_debate,
                "dialectic": dialectic, "structure": structure,
            })

        # ── Phase 1 — Independent positions (blind) ──────────────────────────
        if phase == "phase1":
            print(f"\n  PHASE 1 — Independent positions ({len(independent_profiles)} analysts, blind)")
            for i, profile in enumerate(independent_profiles):
                if any(r["name"] == profile["name"] for r in positions):
                    print(f"    [{i+1}/{len(independent_profiles)}] {profile['name']}: skipping (checkpoint)")
                    continue

                print(f"\n    [{i+1}/{len(independent_profiles)}] {profile['name']} analyzing...")
                focus_keys = [kw.split()[0].lower() for kw in profile.get("extraction_mandate", [])]
                agent_context = get_agent_context(deal_data, focus_keys)
                try:
                    response_text = run_agent(
                        profile=profile, question=question, deal_context=agent_context,
                        raw_doc_snippets=raw_snippets, investor_context=investor_context,
                        prior_diligence_context=prior_diligence_context,
                        mode="independent",
                    )
                except Exception as e:
                    response_text = f"[ERROR] {str(e)}"

                preview = response_text[:280] + "..." if len(response_text) > 280 else response_text
                print(f"      {preview}")
                # Self-edit: agent distills its own analysis to 400-500 words for meta-grader
                print(f"      [Self-editing for IC memo...]")
                executive_cut = self_edit_response(profile, response_text)
                positions.append({
                    "name": profile["name"],
                    "role": profile["role"],
                    "response": response_text,        # full — for longform
                    "executive_cut": executive_cut,   # distilled — for meta-grader
                })
                _save("phase1")
                if i < len(independent_profiles) - 1:
                    time.sleep(5)
            phase = "phase2"
            _save(phase)

        # ── Phase 2 — Crux debate (one call) ─────────────────────────────────
        if phase == "phase2":
            print(f"\n  PHASE 2 — Surfacing and resolving cruxes...")
            crux_debate = run_crux_debate(positions, deal_data, max_cruxes=MAX_CRUXES)
            n_cruxes = len(crux_debate.get("cruxes", []))
            pc = crux_debate.get("provisional_consensus", {})
            print(f"    Provisional consensus: {pc.get('direction','?')} @ {pc.get('confidence','?')}/10")
            print(f"    {n_cruxes} crux(es) surfaced and resolved.")
            phase = "phase3"
            _save(phase)

        # ── Phase 3 — Adversary + structure ──────────────────────────────────
        if phase == "phase3":
            consensus_brief = _format_consensus_brief(crux_debate)

            if dialectician_profile and not dialectic:
                print(f"\n  PHASE 3 — The Dialectician (argues against consensus)...")
                try:
                    dialectic = run_agent(
                        profile=dialectician_profile, question=question,
                        deal_context=get_agent_context(
                            deal_data,
                            [kw.split()[0].lower() for kw in dialectician_profile.get("extraction_mandate", [])]),
                        prior_responses=positions, raw_doc_snippets=raw_snippets,
                        investor_context=investor_context,
                        prior_diligence_context=prior_diligence_context,
                        mode="consensus", debate_context=consensus_brief, max_tokens=1800,
                    )
                except Exception as e:
                    dialectic = f"[ERROR] {str(e)}"
                _save("phase3")
                time.sleep(5)

            if structurer_profile and not structure:
                print(f"\n  PHASE 3 — The Structurer (resolved-picture deal design)...")
                # Give the Structurer the resolved cruxes + the Dialectician's stress test.
                structurer_context = consensus_brief
                if dialectic:
                    structurer_context += "\n\nADVERSARIAL STRESS TEST (Dialectician):\n" + dialectic
                try:
                    structure = run_agent(
                        profile=structurer_profile, question=question,
                        deal_context=get_agent_context(
                            deal_data,
                            [kw.split()[0].lower() for kw in structurer_profile.get("extraction_mandate", [])]),
                        prior_responses=positions, raw_doc_snippets=raw_snippets,
                        investor_context=investor_context,
                        prior_diligence_context=prior_diligence_context,
                        mode="consensus", debate_context=structurer_context, max_tokens=1800,
                    )
                except Exception as e:
                    structure = f"[ERROR] {str(e)}"
                _save("phase3")
            phase = "synthesis"
            _save(phase)

        # ── Phase 4 — Memo synthesis ─────────────────────────────────────────
        debate_context = _build_debate_context(crux_debate, dialectic, structure)

        print("\n\nMemo Author synthesizing IC Memo, DD Summary, and Question Bank...")
        grades = evaluate_round(question, positions, deal_data,
                                prior_context=prior_diligence_context, round_num=round_num,
                                debate_context=debate_context)
        print(format_grades_for_display(grades))

        # Update state
        rec = grades.get("recommendation", grades.get("consensus_recommendation", {}))
        record_conviction(state,
            recommendation=rec.get("direction", "UNKNOWN"),
            confidence=rec.get("confidence", 0),
            summary=rec.get("one_line", rec.get("summary", "")))

        synthesis = grades.get("_synthesis", {})
        q_bank = synthesis.get("questions", {})
        new_questions = []
        for q in q_bank.get("bucket_1_agent_questions", []):
            new_questions.append({"question": q.get("question",""), "agent": q.get("agent",""),
                                   "priority": q.get("priority",3), "bucket": "agent_mandatory"})
        for item in q_bank.get("bucket_2_standard_dd_gaps", []):
            new_questions.append({"question": item.get("item",""), "agent": "Standard DD",
                                   "priority": 3 if item.get("urgency")=="Gating" else 4,
                                   "bucket": "standard_dd"})
        add_questions(state, new_questions)

        thesis = synthesis.get("memo", {}).get("investment_thesis", {})
        if thesis:
            record_thesis_evolution(state, str(thesis))
        save_state(OUTPUT_DIR, company, state)

        # Build the response set the memo writer + feedback expect: independent
        # positions plus the two debate-phase agents, so all voices are captured.
        round_responses = list(positions)
        if dialectician_profile and dialectic:
            round_responses.append({"name": "The Dialectician",
                                    "role": dialectician_profile["role"], "response": dialectic})
        if structurer_profile and structure:
            round_responses.append({"name": "The Structurer",
                                    "role": structurer_profile["role"], "response": structure})

        # Feedback skipped — non-interactive mode

        # Write memo
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        delta = get_delta_summary(state) if round_num > 1 else {}
        memo_path = write_memo(
            question=question, company=company, sector=sector, stage=stage,
            round_num=round_num, responses=round_responses, grades=grades,
            output_dir=company_output_dir, timestamp=timestamp,
            synthesis=synthesis, state=state, delta=delta,
        )
        print(f"\nMemo saved to {memo_path}")

        # Long-Form Diligence Memo (textbook depth, .docx). The heaviest output:
        # three synthesis passes plus data-room image extraction. Gated by `longform`.
        if longform:
            try:
                from agents.meta_grader import synthesize_longform
                from utils.longform_writer import write_longform_memo
                raw_text = "\n\n".join(
                    f"[{d['source']} p.{d.get('page','?')}] {d['content']}" for d in documents
                )
                print("\nBuilding Long-Form Diligence Memo (textbook depth, 3 synthesis passes)...")
                lf_content = synthesize_longform(
                    question, positions, deal_data, raw_text=raw_text,
                    debate_context=debate_context, prior_context=prior_diligence_context,
                    round_num=round_num,
                )
                lf_path = write_longform_memo(
                    company, sector, stage, round_num, timestamp, lf_content,
                    data_path=data_path, output_dir=company_output_dir, state=state,
                )
                print(f"Long-Form Diligence Memo saved to {lf_path}")
            except Exception as e:
                print(f"  [Long-Form memo failed: {e}]")

        clear_checkpoint(company, round_num)
        print("  [Checkpoint cleared]")

        # Single-pass mode — run once and exit
        print("\nHarkness session complete.")
        unanswered = get_unanswered_questions(state)
        if unanswered:
            print(f"  {len(unanswered)} questions open for next session.")
        break


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else None
    data = sys.argv[2] if len(sys.argv) > 2 else None
    run_debate(question=q, data_path=data)
