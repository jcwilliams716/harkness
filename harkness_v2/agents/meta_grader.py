# agents/meta_grader.py — Harkness v2
# Meta-agent that evaluates all agent responses, provides dimensional scoring,
# identifies groupthink, and recommends structural changes.

import anthropic
import json

client = anthropic.Anthropic()
MODEL = "claude-sonnet-4-20250514"

GRADING_PROMPT = """You are the Meta-Agent Grader for an investment diligence roundtable called Harkness.
You are reviewing responses from {num_agents} expert agents who just debated the following question:

QUESTION: {question}

COMPANY CONTEXT: {company_name} ({sector}, {stage})

AGENT RESPONSES:
{responses_text}

---

Evaluate the roundtable on these dimensions. Be SPECIFIC — cite agent names and quotes.

Return ONLY valid JSON (no markdown fences):

{{
    "agent_grades": [
        {{
            "agent": "agent name",
            "clarity": {{ "score": 1-10, "note": "one sentence" }},
            "sourcing": {{ "score": 1-10, "note": "one sentence" }},
            "analytical_depth": {{ "score": 1-10, "note": "one sentence" }},
            "role_alignment": {{ "score": 1-10, "note": "one sentence" }},
            "deal_specificity": {{ "score": 1-10, "note": "did they cite specific data from this deal?" }},
            "overall": 1-10,
            "feedback": "2-3 sentences of specific improvement advice"
        }}
    ],
    "strongest_response": {{
        "agent": "name",
        "reason": "2-3 sentences explaining why"
    }},
    "weakest_response": {{
        "agent": "name",
        "reason": "2-3 sentences explaining why"
    }},
    "groupthink_alert": {{
        "detected": true/false,
        "details": "what are all agents agreeing on that deserves more scrutiny?"
    }},
    "critical_gaps": ["list of important questions/areas that NO agent addressed"],
    "consensus_recommendation": {{
        "direction": "INVEST / PASS / NEEDS MORE DILIGENCE",
        "confidence": 1-10,
        "summary": "3-4 sentence investment takeaway synthesizing all agents"
    }},
    "memo_quality_score": 1-10,
    "structural_recommendations": {{
        "agents_to_improve": ["agent names that need prompt refinement"],
        "agents_to_consider_adding": ["any missing perspectives"],
        "agents_to_consider_removing": ["any redundant agents"],
        "reasoning": "2-3 sentences"
    }}
}}
"""


def evaluate_round(
    question: str,
    responses: list[dict],
    deal_data: dict,
) -> dict:
    """
    Evaluate all agent responses for a debate round.

    Args:
        question: The debate question
        responses: List of dicts with 'name' and 'response' keys
        deal_data: Extracted deal data for context

    Returns:
        Parsed grading dict
    """
    responses_text = "\n\n".join(
        f"--- {r['name']} ({r.get('role', 'Unknown Role')}) ---\n{r['response']}"
        for r in responses
    )

    prompt = GRADING_PROMPT.format(
        num_agents=len(responses),
        question=question,
        company_name=deal_data.get("company_name", "Unknown"),
        sector=deal_data.get("sector", "Unknown"),
        stage=deal_data.get("stage", "Unknown"),
        responses_text=responses_text,
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        temperature=0.2,
        system="You are a senior investment committee chair grading analyst presentations. Be rigorous and specific. Return only valid JSON.",
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
    if raw.endswith("```"):
        raw = raw.rsplit("```", 1)[0]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw_grading": raw, "_parse_error": True}


def format_grades_for_display(grades: dict) -> str:
    """Format grading results for terminal display."""
    lines = []
    lines.append("\n" + "=" * 60)
    lines.append("META-AGENT EVALUATION")
    lines.append("=" * 60)

    if "_parse_error" in grades:
        lines.append("[WARN] Could not parse structured grades. Raw output:")
        lines.append(grades.get("_raw_grading", "No output")[:2000])
        return "\n".join(lines)

    # Agent grades
    for ag in grades.get("agent_grades", []):
        lines.append(f"\n  {ag['agent']}: {ag['overall']}/10")
        lines.append(f"    Clarity: {ag.get('clarity', {}).get('score', '?')}/10")
        lines.append(f"    Sourcing: {ag.get('sourcing', {}).get('score', '?')}/10")
        lines.append(f"    Depth: {ag.get('analytical_depth', {}).get('score', '?')}/10")
        lines.append(f"    Role Fit: {ag.get('role_alignment', {}).get('score', '?')}/10")
        lines.append(f"    Deal Specificity: {ag.get('deal_specificity', {}).get('score', '?')}/10")
        lines.append(f"    Feedback: {ag.get('feedback', 'N/A')}")

    # Strongest / Weakest
    strongest = grades.get("strongest_response", {})
    weakest = grades.get("weakest_response", {})
    lines.append(f"\n  Strongest: {strongest.get('agent', '?')} — {strongest.get('reason', '')}")
    lines.append(f"  Weakest: {weakest.get('agent', '?')} — {weakest.get('reason', '')}")

    # Groupthink
    gt = grades.get("groupthink_alert", {})
    if gt.get("detected"):
        lines.append(f"\n  GROUPTHINK WARNING: {gt.get('details', '')}")

    # Gaps
    gaps = grades.get("critical_gaps", [])
    if gaps:
        lines.append(f"\n  Critical Gaps: {', '.join(gaps)}")

    # Consensus
    consensus = grades.get("consensus_recommendation", {})
    lines.append(f"\n  RECOMMENDATION: {consensus.get('direction', '?')} "
                 f"(Confidence: {consensus.get('confidence', '?')}/10)")
    lines.append(f"  {consensus.get('summary', '')}")

    lines.append(f"\n  Memo Quality: {grades.get('memo_quality_score', '?')}/10")
    lines.append("=" * 60)

    return "\n".join(lines)
