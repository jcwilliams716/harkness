# agents/feedback_memory.py — Harkness v2
# Persistent feedback per agent. Tracks scores, comments, and trends
# to inject into agent prompts for iterative improvement.

import os
import json
from datetime import datetime

FEEDBACK_DIR = "feedback_logs"
os.makedirs(FEEDBACK_DIR, exist_ok=True)


def save_feedback(agent_name: str, question: str, comment: str, score: int, round_num: int = 1):
    """Save feedback for an agent."""
    log_entry = {
        "agent": agent_name,
        "question": question,
        "comment": comment,
        "score": score,
        "round": round_num,
        "timestamp": datetime.now().isoformat(),
    }
    filepath = os.path.join(FEEDBACK_DIR, f"{agent_name}.jsonl")
    with open(filepath, "a") as f:
        f.write(json.dumps(log_entry) + "\n")


def get_recent_feedback(agent_name: str, n: int = 5) -> list[dict]:
    """Get the n most recent feedback entries for an agent."""
    filepath = os.path.join(FEEDBACK_DIR, f"{agent_name}.jsonl")
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r") as f:
        lines = f.readlines()[-n:]
    return [json.loads(line) for line in lines if line.strip()]


def get_feedback_trend(agent_name: str) -> dict:
    """Compute score trend for an agent."""
    entries = get_recent_feedback(agent_name, n=20)
    if not entries:
        return {"avg_score": None, "trend": "no data", "total_responses": 0}

    scores = [e["score"] for e in entries if "score" in e]
    if len(scores) < 2:
        return {
            "avg_score": scores[0] if scores else None,
            "trend": "insufficient data",
            "total_responses": len(scores),
        }

    avg = sum(scores) / len(scores)
    recent_avg = sum(scores[-5:]) / len(scores[-5:])
    earlier_avg = sum(scores[:-5]) / max(len(scores[:-5]), 1)

    if recent_avg > earlier_avg + 0.5:
        trend = "improving"
    elif recent_avg < earlier_avg - 0.5:
        trend = "declining"
    else:
        trend = "stable"

    return {
        "avg_score": round(avg, 2),
        "trend": trend,
        "total_responses": len(scores),
        "recent_avg": round(recent_avg, 2),
    }


def format_feedback_for_prompt(agent_name: str) -> str:
    """Format recent feedback into a string for injection into agent prompts."""
    feedback = get_recent_feedback(agent_name, n=3)
    if not feedback:
        return ""

    trend = get_feedback_trend(agent_name)
    parts = ["RECENT FEEDBACK ON YOUR PAST RESPONSES:"]
    for f in feedback:
        parts.append(f"- Score {f.get('score', '?')}/10: {f.get('comment', 'No comment')}")

    if trend["avg_score"]:
        parts.append(f"\nYour average score: {trend['avg_score']}/10 (trend: {trend['trend']})")
        if trend["trend"] == "declining":
            parts.append("WARNING: Your scores are declining. Focus on specificity and grounding in deal data.")

    return "\n".join(parts)
