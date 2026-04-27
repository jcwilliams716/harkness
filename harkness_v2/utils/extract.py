# utils/extract.py — Harkness v2
# Pre-extracts structured deal data from uploaded documents using Claude.
# Each agent receives ONLY the data relevant to their extraction_focus,
# ensuring responses are grounded in specific deal details.

import anthropic
import json
import os

client = anthropic.Anthropic()
MODEL = "claude-sonnet-4-20250514"


def extract_deal_data(documents: list[dict]) -> dict:
    """
    Takes raw document text and extracts structured deal data across all dimensions.
    Returns a dict keyed by extraction category.
    """
    combined_text = "\n\n---DOCUMENT BREAK---\n\n".join(
        f"[Source: {doc.get('source', 'Unknown')}, Page: {doc.get('page', 'N/A')}]\n{doc['content']}"
        for doc in documents
    )

    # Truncate if too long (leave room for system prompt)
    if len(combined_text) > 150_000:
        combined_text = combined_text[:150_000] + "\n\n[...TRUNCATED...]"

    extraction_prompt = """Analyze the following deal documents and extract structured data into these categories.
For EVERY piece of data you extract, include the source document name and page/section reference.
If a category has no relevant data in the documents, say "NOT FOUND IN DOCS" — do not guess.

Return ONLY valid JSON with these keys:

{
    "company_name": "string",
    "sector": "string",
    "stage": "string (e.g., Seed, Series A, Series B)",
    "technology": {
        "core_product": "string",
        "technical_claims": ["list of specific claims with source references"],
        "tech_stack": "string if mentioned",
        "IP_mentions": ["any patents, proprietary tech, or moats mentioned"],
        "R&D_details": "string"
    },
    "financials": {
        "revenue": "string with figure and source",
        "burn_rate": "string with figure and source",
        "margins": "string with figure and source",
        "projections": ["list of forward-looking figures with timeframes"],
        "unit_economics": {
            "CAC": "string if mentioned",
            "LTV": "string if mentioned",
            "ACV": "string if mentioned",
            "gross_margin": "string if mentioned"
        },
        "fundraising": {
            "round_size": "string if mentioned",
            "valuation": "string if mentioned",
            "prior_rounds": "string if mentioned",
            "investors": ["list if mentioned"]
        }
    },
    "team": {
        "founders": ["list with names, titles, and backgrounds if available"],
        "team_size": "string if mentioned",
        "key_hires": ["notable hires or hiring plans"],
        "org_notes": "any organizational details"
    },
    "market": {
        "TAM": "string with figure and methodology if mentioned",
        "SAM": "string if mentioned",
        "SOM": "string if mentioned",
        "competitors": ["named competitors with context"],
        "positioning": "how the company differentiates",
        "market_trends": ["relevant trends mentioned"]
    },
    "GTM": {
        "sales_motion": "string (e.g., PLG, enterprise sales, hybrid)",
        "customers": ["named customers or customer types"],
        "pipeline": "string if mentioned",
        "partnerships": ["named partnerships"],
        "channels": ["acquisition channels mentioned"]
    },
    "risks": {
        "stated_risks": ["risks the company acknowledges"],
        "regulatory": "any regulatory mentions",
        "competition_risk": "string",
        "execution_risk": "string"
    }
}

DOCUMENTS:
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=8000,
        temperature=0.0,
        system="You are a precise data extraction assistant. Extract structured deal data from investment documents. Return ONLY valid JSON, no markdown fences, no commentary.",
        messages=[
            {"role": "user", "content": extraction_prompt + combined_text}
        ],
    )

    raw_text = response.content[0].text.strip()

    # Clean up any markdown fences
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1]
    if raw_text.endswith("```"):
        raw_text = raw_text.rsplit("```", 1)[0]
    raw_text = raw_text.strip()

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        print(f"[WARN] Failed to parse extraction JSON. Raw output:\n{raw_text[:500]}")
        return {"_raw_extraction": raw_text, "_parse_error": True}


def get_agent_context(deal_data: dict, extraction_focus: list[str]) -> str:
    """
    Filters the full deal_data dict down to only the sections relevant
    to a specific agent's extraction_focus. Returns formatted string.
    """
    # Map extraction focus keywords to deal_data keys
    focus_map = {
        "technology": ["technology"],
        "IP": ["technology"],
        "technical_claims": ["technology"],
        "R&D": ["technology"],
        "product_architecture": ["technology"],
        "revenue": ["financials"],
        "burn_rate": ["financials"],
        "margins": ["financials"],
        "unit_economics": ["financials"],
        "projections": ["financials"],
        "capital_needs": ["financials"],
        "financials": ["financials"],
        "team": ["team"],
        "hiring_plan": ["team"],
        "operations": ["team"],
        "milestones": ["team"],
        "timeline": ["team"],
        "org_structure": ["team"],
        "market_size": ["market"],
        "TAM": ["market"],
        "competition": ["market"],
        "positioning": ["market"],
        "comparable_deals": ["market"],
        "round_terms": ["financials"],
        "GTM": ["GTM"],
        "sales_motion": ["GTM"],
        "customers": ["GTM"],
        "pipeline": ["GTM"],
        "CAC": ["financials", "GTM"],
        "channels": ["GTM"],
        "partnerships": ["GTM"],
        "risks": ["risks"],
        "weaknesses": ["risks"],
        "assumptions": ["risks"],
        "red_flags": ["risks"],
        "sector": ["market"],
        "stage": [],
        "round_size": ["financials"],
        "valuation": ["financials"],
        "comparable_companies": ["market"],
    }

    relevant_keys = set()
    for focus in extraction_focus:
        for key in focus_map.get(focus, []):
            relevant_keys.add(key)

    # Always include company basics
    context_parts = []
    for key in ["company_name", "sector", "stage"]:
        if key in deal_data:
            context_parts.append(f"{key}: {deal_data[key]}")

    for key in relevant_keys:
        if key in deal_data:
            context_parts.append(f"\n## {key.upper()}\n{json.dumps(deal_data[key], indent=2)}")

    return "\n".join(context_parts) if context_parts else "No structured data extracted for your focus area."


def save_extraction(deal_data: dict, output_dir: str = "output"):
    """Save extracted deal data for reference."""
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "deal_extraction.json")
    with open(path, "w") as f:
        json.dump(deal_data, f, indent=2)
    print(f"[OK] Deal extraction saved to {path}")
    return path
