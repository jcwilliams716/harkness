# utils/diligence_state.py — Harkness v2.2
# Manages persistent diligence state across rounds.
# Tracks documents, questions, conviction history, and thesis evolution.

import os
import json
from datetime import datetime


def _state_path(output_dir: str, company: str) -> str:
    safe = company.replace(" ", "_").replace("/", "_")
    return os.path.join(output_dir, safe, "diligence_state.json")


def load_state(output_dir: str, company: str) -> dict:
    """Load existing diligence state or return a fresh one."""
    path = _state_path(output_dir, company)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {
        "company": company,
        "current_round": 1,
        "documents": {},
        "questions": [],
        "conviction_history": [],
        "thesis_evolution": [],
        "created_at": datetime.now().isoformat(),
    }


def save_state(output_dir: str, company: str, state: dict):
    """Persist state to disk."""
    path = _state_path(output_dir, company)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    state["updated_at"] = datetime.now().isoformat()
    with open(path, "w") as f:
        json.dump(state, f, indent=2)


def register_documents(state: dict, data_path: str) -> list[str]:
    """
    Scan data_path and register any new documents into state.
    Returns list of newly added filenames.
    """
    current_round = state["current_round"]
    existing = set(state["documents"].keys())
    new_docs = []

    for root, _, files in os.walk(data_path):
        for fname in files:
            if fname.startswith("."):
                continue
            if fname not in existing:
                state["documents"][fname] = {
                    "round_added": current_round,
                    "path": os.path.join(root, fname),
                }
                new_docs.append(fname)

    return new_docs


def check_intake(intake_dir: str, company: str) -> list[str]:
    """
    Check intake/<company>/ for new documents waiting to be processed.
    Returns list of file paths found.
    """
    company_intake = os.path.join(intake_dir, company.replace(" ", "_"))
    if not os.path.exists(company_intake):
        # Also check intake root for loose files
        if os.path.exists(intake_dir):
            files = [
                os.path.join(intake_dir, f)
                for f in os.listdir(intake_dir)
                if os.path.isfile(os.path.join(intake_dir, f)) and not f.startswith(".")
            ]
            return files
        return []
    return [
        os.path.join(company_intake, f)
        for f in os.listdir(company_intake)
        if os.path.isfile(os.path.join(company_intake, f)) and not f.startswith(".")
    ]


def move_intake_to_data(intake_files: list[str], data_path: str) -> list[str]:
    """
    Move files from intake into the data directory.
    Returns list of destination paths.
    """
    import shutil
    os.makedirs(data_path, exist_ok=True)
    moved = []
    for src in intake_files:
        fname = os.path.basename(src)
        dst = os.path.join(data_path, fname)
        shutil.move(src, dst)
        moved.append(dst)
        print(f"  [INTAKE] Moved: {fname} → data/")
    return moved


def add_questions(state: dict, questions: list[dict]):
    """
    Add new questions to state. Each question dict should have:
    - question: str
    - agent: str
    - priority: int (1-5)
    - bucket: "agent_mandatory" | "standard_dd"
    """
    current_round = state["current_round"]
    for q in questions:
        state["questions"].append({
            "id": f"q{len(state['questions']) + 1}",
            "question": q.get("question", ""),
            "agent": q.get("agent", ""),
            "priority": q.get("priority", 3),
            "bucket": q.get("bucket", "agent_mandatory"),
            "round_asked": current_round,
            "status": "unanswered",
            "round_answered": None,
            "answer_summary": None,
        })


def mark_questions_answered(state: dict, answered_ids: list[str], answer_summaries: dict):
    """Mark specific questions as answered with brief summaries."""
    current_round = state["current_round"]
    for q in state["questions"]:
        if q["id"] in answered_ids:
            q["status"] = "answered"
            q["round_answered"] = current_round
            q["answer_summary"] = answer_summaries.get(q["id"], "")


def record_conviction(state: dict, recommendation: str, confidence: int, summary: str):
    """Record conviction for the current round."""
    state["conviction_history"].append({
        "round": state["current_round"],
        "recommendation": recommendation,
        "confidence": confidence,
        "summary": summary,
        "recorded_at": datetime.now().isoformat(),
    })


def record_thesis_evolution(state: dict, thesis: str):
    """Record the thesis narrative for this round."""
    state["thesis_evolution"].append({
        "round": state["current_round"],
        "thesis": thesis,
        "recorded_at": datetime.now().isoformat(),
    })


def advance_round(state: dict):
    """Increment the round counter."""
    state["current_round"] += 1


def get_prior_context(state: dict) -> str:
    """
    Format prior round context for injecting into agent prompts.
    Tells agents what was already asked, what changed, what's new.
    """
    if state["current_round"] == 1:
        return ""

    lines = [f"\n\n{'='*60}",
             f"PRIOR DILIGENCE CONTEXT — Round {state['current_round']} of ongoing process",
             f"{'='*60}"]

    # Conviction history
    if state["conviction_history"]:
        lines.append("\nCONVICTION HISTORY:")
        for entry in state["conviction_history"]:
            lines.append(f"  Round {entry['round']}: {entry['recommendation']} "
                        f"(Confidence: {entry['confidence']}/10) — {entry['summary']}")

    # New documents this round
    current_round = state["current_round"]
    new_docs = [fname for fname, meta in state["documents"].items()
                if meta["round_added"] == current_round]
    if new_docs:
        lines.append(f"\nNEW DOCUMENTS ADDED THIS ROUND:")
        for doc in new_docs:
            lines.append(f"  - {doc}")

    # Outstanding questions
    unanswered = [q for q in state["questions"] if q["status"] == "unanswered"]
    if unanswered:
        lines.append(f"\nOUTSTANDING QUESTIONS FROM PRIOR ROUNDS ({len(unanswered)} unresolved):")
        for q in unanswered[:10]:  # Cap at 10 to avoid prompt bloat
            lines.append(f"  [{q['agent']}] {q['question']}")

    # Recently answered questions
    just_answered = [q for q in state["questions"]
                     if q["status"] == "answered" and q["round_answered"] == current_round]
    if just_answered:
        lines.append(f"\nQUESTIONS RESOLVED THIS ROUND:")
        for q in just_answered:
            lines.append(f"  [{q['agent']}] {q['question']}")
            if q.get("answer_summary"):
                lines.append(f"    → {q['answer_summary']}")

    lines.append(f"\nFocus on what has CHANGED or been RESOLVED since Round "
                 f"{current_round - 1}. Do not repeat prior analysis unless new evidence warrants it.")

    return "\n".join(lines)


def get_unanswered_questions(state: dict) -> list[dict]:
    """Return all unanswered questions sorted by priority."""
    return sorted(
        [q for q in state["questions"] if q["status"] == "unanswered"],
        key=lambda x: x.get("priority", 3)
    )


def get_delta_summary(state: dict) -> dict:
    """
    Compute what changed between last round and current round.
    Used for the delta banner in IC Memo.
    """
    history = state["conviction_history"]
    if len(history) < 2:
        return {}

    prev = history[-2]
    curr = history[-1]
    current_round = state["current_round"]

    new_docs = [fname for fname, meta in state["documents"].items()
                if meta["round_added"] == current_round]

    just_answered = [q for q in state["questions"]
                     if q["status"] == "answered" and q["round_answered"] == current_round]

    return {
        "prev_recommendation": prev["recommendation"],
        "prev_confidence": prev["confidence"],
        "curr_recommendation": curr["recommendation"],
        "curr_confidence": curr["confidence"],
        "new_docs": new_docs,
        "questions_resolved": len(just_answered),
        "questions_still_open": len(get_unanswered_questions(state)),
        "conviction_changed": prev["recommendation"] != curr["recommendation"],
    }
