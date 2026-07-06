# agents/meta_grader.py — Harkness v2.2
# Promoted from grader to MEMO AUTHOR.
# Reads all agent outputs and synthesizes:
#   1. Full IC Memo content (single confident voice — Infinite Capital's view)
#   2. Curated question bank (agent mandatory + standard DD gaps)
#   3. DD summary organized by diligence area
#   4. Agent scorecard (retained for internal quality tracking)

import anthropic
import json

client = anthropic.Anthropic()
MODEL = "claude-opus-4-6"


# ── Prompt 1: IC Memo Synthesis ───────────────────────────────────────────────

MEMO_SYNTHESIS_PROMPT = """You are the Memo Author for Infinite Capital, a venture capital firm writing checks from $100K–$5M directly and up to $100M via SPVs.

You have received two things from the investment roundtable on the company below: (1) each analyst's INDEPENDENT position, formed without seeing the others, and (2) the resolved DEBATE — the genuine disagreements between them, argued on both sides and reasoned to a verdict. Your job is NOT to summarize either. Your job is to write Infinite Capital's definitive investment memo — a single, confident, first-person institutional voice, as if written by a senior partner who ran the debate and formed a clear view.

Write like Bessemer Venture Partners writes their memos: opinionated, direct, specific. "We believe." "We are concerned about X but have resolved it because Y." "The single most important insight from our diligence is Z."

The independent positions are your raw research. The debate is where the real judgments were made. Do not paper over the cruxes by averaging opinions — for each crux, state how we resolved it and why. Your conviction must reflect the debate. Map resolved cruxes into the risks_and_mitigants section (the disagreement becomes contrarian_take vs our_view) and let the Structurer's verdict drive deal_terms.

QUALITY BAR (this is a GP-ready document — write to it):
- Every assertion carries a specific fact: a number, a named company, a date, a dollar figure, a percentage, a person. "Strong team" is banned; "the two founders shipped X to Y customers at Z" is the standard.
- Where the documents lack a number, say so plainly and state what you would need. Never fabricate figures or fill gaps with vague optimism.
- Each prose field is 2 to 4 full sentences of substance, not a fragment. Do not pad, but do not leave a field thin.
- Write in clean institutional English. No em dashes. No hedging filler ("it seems", "potentially", "arguably"). State the view, then the evidence.
- Numbers must be internally consistent: scenario probabilities sum to 100, the weighted return reflects the scenarios you listed.

COMPANY: {company_name}
SECTOR: {sector}
STAGE: {stage}
ROUND: {round_num}

INDEPENDENT ANALYST POSITIONS:
{responses_text}

{debate_context}

PRIOR DILIGENCE CONTEXT (if any):
{prior_context}

---

Return ONLY valid JSON (no markdown fences). Structure:

{{
  "recommendation": {{
    "direction": "INVEST — [position size] / PASS / NEEDS MORE DILIGENCE",
    "position_size": "Lead $Xm / SPV $Xm / Direct $Xm / Tracking $Xk / Pass",
    "confidence": 1-10,
    "one_line": "Single sentence — the sharpest possible statement of our view on this deal."
  }},

  "conviction_scorecard": [
    {{ "driver": "Valuation vs Comps", "score": 1-5, "our_take": "One sharp sentence with a specific number or comp." }},
    {{ "driver": "TAM / Zero-to-One", "score": 1-5, "our_take": "One sharp sentence." }},
    {{ "driver": "Team", "score": 1-5, "our_take": "One sharp sentence." }},
    {{ "driver": "Technical Moat", "score": 1-5, "our_take": "One sharp sentence." }},
    {{ "driver": "Macro Timing", "score": 1-5, "our_take": "One sharp sentence." }},
    {{ "driver": "Scalability", "score": 1-5, "our_take": "One sharp sentence." }}
  ],

  "bull_case": ["Three to four crisp bull points, each one sentence with a specific fact."],
  "bear_case": ["Three to four crisp bear points, each one sentence with a specific fact."],

  "investment_thesis": {{
    "why_this_fits_ic_mandate": "2-3 sentences on why this deal fits Infinite Capital's strategy and check size.",
    "what_they_do": "Plain English explanation of the business — what it does, how it makes money, why customers buy it. No jargon.",
    "why_now": "The specific timing argument. Why is this the right moment for this company?",
    "path_to_10x": "The specific return path IC sees. Be concrete about the exit scenario and magnitude."
  }},

  "team": {{
    "what_we_like": "What specifically impresses us about this team. Names, accomplishments, pattern recognition.",
    "what_concerns_us": "Honest assessment of gaps, risks, or question marks about the team.",
    "key_hires_needed": "The 2-3 most important hires this company needs to make.",
    "our_view": "2-3 sentence character assessment in IC's voice — not a resume."
  }},

  "market_and_competition": {{
    "tam_sam": "Market size with methodology. Be specific — bottom-up preferred.",
    "why_now_market": "The demand catalyst. What changed recently that makes this market ripe?",
    "competitive_map": "Who else is doing this, how they compare, and Peak's specific edge or lack thereof.",
    "moat_assessment": "Is the competitive advantage real and defensible? Be direct."
  }},

  "financial_analysis": {{
    "snapshot": "Key financials: revenue, growth rate, margins, burn, runway. Be specific with numbers from the documents.",
    "model_quality": "Is this financial model credible? What assumptions are we most skeptical of?",
    "unit_economics": "CAC, LTV, payback, gross margin — whatever is most relevant to this business.",
    "stress_tests": "2-3 specific stress tests with outcomes. What does the return profile look like if key assumptions are wrong?",
    "missing_data": "What critical financial information was NOT in the data room that we need."
  }},

  "scenario_analysis": {{
    "scenarios": [
      {{
        "label": "Disaster",
        "description": "What kills this company",
        "probability": "X%",
        "exit_value": "$XM",
        "return_to_ic": "0x",
        "years": 2
      }},
      {{
        "label": "Fizzle",
        "description": "Survives but disappoints",
        "probability": "X%",
        "exit_value": "$XM",
        "return_to_ic": "1x",
        "years": 4
      }},
      {{
        "label": "Base Case",
        "description": "Executes reasonably well",
        "probability": "X%",
        "exit_value": "$XM",
        "return_to_ic": "Xx",
        "years": 7
      }},
      {{
        "label": "Strong Exit",
        "description": "Beats plan on key metrics",
            "probability": "X%",
        "exit_value": "$XM",
        "return_to_ic": "Xx",
        "years": 6
      }},
      {{
        "label": "Breakout",
        "description": "Category-defining outcome",
        "probability": "X%",
        "exit_value": "$XM",
        "return_to_ic": "Xx",
        "years": 8
      }}
    ],
    "weighted_expected_return": "Xx",
    "weighted_irr": "X%"
  }},

  "risks_and_mitigants": [
    {{
      "risk": "The specific risk — one sharp sentence.",
      "contrarian_take": "The strongest argument that this risk is overblown or wrong.",
      "our_view": "Do we agree with the concern or the contrarian? Why? Be direct.",
      "severity": "Fatal / High / Medium / Low"
    }}
  ],

  "deal_terms": {{
    "valuation": "Pre-money, post-money, implied multiples vs comps.",
    "instrument": "Recommended instrument and key terms.",
    "ownership": "Expected ownership at close, fully diluted.",
    "milestone_triggers": "What milestones would move us up or down in position size.",
    "our_ask": "Any specific terms, rights, or protections we want."
  }},

  "thesis_evolution": "Only populate if round > 1. What changed since the last round? Did any prior concerns get resolved? Did new concerns emerge? How has our conviction moved?",

  "memo_quality_score": 1-10,

  "agent_grades": [
    {{
      "agent": "agent name",
      "overall": 1-10,
      "clarity": 1-10,
      "sourcing": 1-10,
      "analytical_depth": 1-10,
      "role_alignment": 1-10,
      "deal_specificity": 1-10,
      "feedback": "2-3 sentences of specific improvement advice"
    }}
  ],

  "strongest_agent": {{ "agent": "name", "reason": "why" }},
  "weakest_agent": {{ "agent": "name", "reason": "why" }},

  "groupthink_alert": {{
    "detected": true,
    "details": "What are all agents agreeing on that deserves more scrutiny?"
  }},

  "structural_recommendations": {{
    "agents_to_improve": ["names"],
    "agents_to_consider_adding": ["perspectives"],
    "agents_to_consider_removing": ["redundant agents"],
    "reasoning": "2-3 sentences"
  }}
}}
"""


# ── Prompt 2: Question Bank ───────────────────────────────────────────────────

QUESTION_BANK_PROMPT = """You are a senior investment partner at Infinite Capital reviewing a diligence roundtable on {company_name}.

Your job is to produce a clean, actionable question bank for a follow-up CEO/team call.

AGENT ROUNDTABLE OUTPUTS:
{responses_text}

QUESTIONS ALREADY ASKED IN PRIOR ROUNDS (do NOT repeat these):
{prior_questions}

---

Produce two buckets of questions:

BUCKET 1 — AGENT MANDATORY QUESTIONS
Each of the following agents proposed their top 5 most important unanswered questions. Review all agent outputs and extract the sharpest, most specific, most impactful questions from each agent. Then curate to remove any duplicates or overlapping questions. Final output should be 15-20 non-overlapping questions ranked by priority.

Agents: {agent_names}

BUCKET 2 — STANDARD DD GAPS
Run a standard Series B venture diligence checklist against what was actually provided in the data room. Flag what is MISSING. This is not about asking questions — it is about identifying what materials and data points a complete Series B data room should contain that were not present.

Standard checklist areas to check:
- Cap table (fully diluted, all rounds, all option grants)
- Audited or reviewed financials (last 2 fiscal years)
- Current monthly burn rate and cash position
- Customer contracts (top 5 by revenue)
- Reference customers (reachable contacts)
- Employee count by function and location
- IP ownership confirmation (assignments from founders)
- Litigation disclosure
- Data room index (complete list of all materials)
- Product roadmap (12-month)
- Sales pipeline with stage and probability
- Board composition and governance docs
- Key person dependencies
- Competitive analysis (company's own view)

Return ONLY valid JSON (no markdown fences):

{{
  "bucket_1_agent_questions": [
    {{
      "priority": 1,
      "question": "Specific question text — phrased as a direct ask to the CEO/team",
      "agent": "Which agent flagged this",
      "why_critical": "One sentence on why this is a gating question",
      "area": "Technology / Financial / Operational / Regulatory / Market / Customer / Team"
    }}
  ],
  "bucket_2_standard_dd_gaps": [
    {{
      "item": "What is missing",
      "why_needed": "Why a Series B investor needs this",
      "urgency": "Gating / Important / Nice to have"
    }}
  ]
}}
"""


# ── Prompt 3: DD Summary ──────────────────────────────────────────────────────

DD_SUMMARY_PROMPT = """You are a senior investment analyst at Infinite Capital writing the Due Diligence Summary appendix for the {company_name} investment memo.

This summary organizes all key findings from the agent roundtable by diligence area. It should read like a structured diligence binder — factual, sourced, organized. This is the work product that backs up the IC Memo.

AGENT ROUNDTABLE OUTPUTS:
{responses_text}

---

Organize findings into the following areas. For each area:
- Summarize the key findings (what we know) — each finding a complete, specific sentence carrying a number, name, or fact, not a fragment
- Flag any red flags or concerns, stated concretely enough to act on
- Note any open items or data gaps
- Cite specific documents or data sources where agents referenced them

Write in clean institutional English with no em dashes. A finding with no supporting specific is not a finding — omit it or move it to open items.

Return ONLY valid JSON (no markdown fences):

{{
  "dd_areas": [
    {{
      "area": "Technology & IP",
      "key_findings": ["finding 1", "finding 2"],
      "red_flags": ["flag 1"],
      "open_items": ["item 1"],
      "sources_cited": ["doc name / page"]
    }},
    {{
      "area": "Financial Model & Unit Economics",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Operations & Execution",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Regulatory & ESG",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Market & GTM",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Customer & Procurement",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Macro Environment",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Historical Comparables & Base Rates",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }},
    {{
      "area": "Team & Org",
      "key_findings": [],
      "red_flags": [],
      "open_items": [],
      "sources_cited": []
    }}
  ]
}}
"""


# ── Prompt 4: Crux Debate ─────────────────────────────────────────────────────
# Runs the debate the analysts never had. Reads independent positions, finds the
# genuine decision-moving disagreements, argues each side at its strongest, and
# resolves them. One call replaces a second full roundtable.

CRUX_DEBATE_PROMPT = """You are the moderator of Infinite Capital's investment roundtable on {company_name}.

The analysts below each wrote their assessment INDEPENDENTLY, without seeing one another. Your job is to run the debate they have not yet had: find where they genuinely disagree, argue each side at its strongest, and reason toward a resolution.

INDEPENDENT ANALYST POSITIONS:
{positions_text}

---

STEP 1 — Provisional consensus: state the recommendation direction and confidence that the weight of these independent positions points to, before any debate.

STEP 2 — Identify the {max_cruxes} most decision-relevant CRUXES: points where analysts reach genuinely OPPOSING conclusions on something that could move the recommendation or the position size. Ignore differences of emphasis or tone. A crux qualifies ONLY if resolving it would change the decision.

STEP 3 — For each crux, run the debate: name the analysts on each side, state each side's claim, then argue each side at its strongest (steelman, grounded in this specific deal), then give your reasoned resolution — which side is stronger and why, or the single piece of evidence that would settle it.

Return ONLY valid JSON (no markdown fences):

{{
  "provisional_consensus": {{
    "direction": "INVEST [size] / PASS / NEEDS MORE DILIGENCE",
    "confidence": 1-10,
    "one_line": "Single sharpest statement of where the independent positions point."
  }},
  "cruxes": [
    {{
      "id": "c1",
      "question": "The disagreement as a sharp either/or question",
      "why_it_matters": "What decision hinges on this — one sentence",
      "side_a": {{ "agents": ["name"], "claim": "one sentence", "steelman": "strongest version of this side" }},
      "side_b": {{ "agents": ["name"], "claim": "one sentence", "steelman": "strongest version of this side" }},
      "resolution": "Reasoned verdict on which side is stronger and why, OR the specific evidence that would settle it"
    }}
  ]
}}
"""


def run_crux_debate(responses: list[dict], deal_data: dict, max_cruxes: int = 3) -> dict:
    """
    Phase 2. Surfaces genuine disagreements from independent positions,
    argues both sides, and resolves them. Uses executive cuts for token efficiency.
    """
    positions_text = _compress_responses(responses)
    print("  [Moderator] Surfacing and debating cruxes...")
    raw = _call_claude(
        CRUX_DEBATE_PROMPT.format(
            company_name=deal_data.get("company_name", "Unknown"),
            positions_text=positions_text,
            max_cruxes=max_cruxes,
        ),
        system="You are a roundtable moderator. Find genuine, decision-relevant disagreements, "
               "argue both sides at their strongest, and resolve them with reasoning. Return only valid JSON.",
        max_tokens=3000,
    )
    return _parse_json(raw, "_raw_crux_debate")


def _call_claude(prompt: str, system: str, max_tokens: int = 6000) -> str:
    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        temperature=0.2,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
    return raw.strip()


def _parse_json(raw: str, fallback_key: str = "_raw") -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {fallback_key: raw, "_parse_error": True}


def _compress_responses(responses: list[dict]) -> str:
    """
    Build meta-grader input from agent responses.
    Uses executive_cut if available (agent self-edited distillation, ~450 words).
    Falls back to simple truncation for debate-phase agents (Dialectician, Structurer)
    which don't go through the self-edit step.
    """
    summaries = []
    for r in responses:
        name = r.get("name", "Unknown")
        role = r.get("role", "")
        # Prefer executive_cut — written by the agent itself, ~450 words, high signal
        text = r.get("executive_cut") or r.get("response", "")
        # For fallback truncation, cap at 2500 chars
        if not r.get("executive_cut"):
            text = text[:2500]
        summaries.append(f"--- {name} ({role}) ---\n{text}")
    return "\n\n".join(summaries)


def synthesize_memo(
    question: str,
    responses: list[dict],
    deal_data: dict,
    prior_context: str = "",
    round_num: int = 1,
    debate_context: str = "",
) -> dict:
    """
    Main synthesis function. Runs all three prompts and returns combined output.

    Returns dict with keys:
      - memo: full IC memo content
      - questions: curated question bank
      - dd_summary: organized DD findings
    """
    # Compress responses to ~150-word summaries — cuts input tokens by ~85%
    # Full responses still available for longform; IC memo/DD/questions use summaries
    compressed = _compress_responses(responses)
    agent_names = ", ".join(r["name"] for r in responses)
    company = deal_data.get("company_name", "Unknown")
    sector = deal_data.get("sector", "Unknown")
    stage = deal_data.get("stage", "Unknown")

    # ── Run Memo Synthesis ────────────────────────────────────────────────────
    print("\n  [Meta-Grader] Synthesizing IC Memo...")
    memo_prompt = MEMO_SYNTHESIS_PROMPT.format(
        company_name=company,
        sector=sector,
        stage=stage,
        round_num=round_num,
        responses_text=compressed,
        debate_context=debate_context or "ROUNDTABLE DEBATE: None recorded for this round.",
        prior_context=prior_context or "None — this is Round 1.",
    )
    memo_raw = _call_claude(
        memo_prompt,
        system="You are a senior investment partner at Infinite Capital writing a definitive IC memo. "
               "Be opinionated, specific, and direct. Write in first person plural (we/our). "
               "Return only valid JSON.",
        max_tokens=6000,
    )
    memo = _parse_json(memo_raw, "_raw_memo")
    if "_parse_error" in memo:
        print(f"  [WARN] IC Memo JSON parse failed. Raw output (first 500 chars):\n  {memo_raw[:500]}")

    # ── Run Question Bank ─────────────────────────────────────────────────────
    print("  [Meta-Grader] Building question bank...")
    prior_q_text = "None" if not prior_context else prior_context

    question_prompt = QUESTION_BANK_PROMPT.format(
        company_name=company,
        responses_text=compressed,
        prior_questions=prior_q_text,
        agent_names=agent_names,
    )
    questions_raw = _call_claude(
        question_prompt,
        system="You are a senior investment partner curating a diligence question bank. "
               "Be specific, prioritized, and non-duplicative. Return only valid JSON.",
        max_tokens=4000,
    )
    questions = _parse_json(questions_raw, "_raw_questions")
    if "_parse_error" in questions:
        print(f"  [WARN] Question Bank JSON parse failed. Raw (first 300 chars):\n  {questions_raw[:300]}")

    # ── Run DD Summary ────────────────────────────────────────────────────────
    print("  [Meta-Grader] Organizing DD summary...")
    dd_prompt = DD_SUMMARY_PROMPT.format(
        company_name=company,
        responses_text=compressed,
    )
    dd_raw = _call_claude(
        dd_prompt,
        system="You are a senior investment analyst writing a structured DD summary. "
               "Be factual, organized, and cite sources. Return only valid JSON.",
        max_tokens=4000,
    )
    dd_summary = _parse_json(dd_raw, "_raw_dd")
    if "_parse_error" in dd_summary:
        print(f"  [WARN] DD Summary JSON parse failed. Raw (first 300 chars):\n  {dd_raw[:300]}")

    return {
        "memo": memo,
        "questions": questions,
        "dd_summary": dd_summary,
    }


def format_memo_for_display(synthesis: dict) -> str:
    """Terminal display of key memo outputs."""
    memo = synthesis.get("memo", {})
    lines = ["\n" + "=" * 60, "HARKNESS — MEMO SYNTHESIS COMPLETE", "=" * 60]

    if "_parse_error" in memo:
        lines.append("[WARN] Memo parse error. Raw output saved.")
        return "\n".join(lines)

    rec = memo.get("recommendation", {})
    lines.append(f"\n  RECOMMENDATION: {rec.get('direction', '?')}")
    lines.append(f"  Confidence: {rec.get('confidence', '?')}/10")
    lines.append(f"  {rec.get('one_line', '')}")

    gt = memo.get("groupthink_alert", {})
    if gt.get("detected"):
        lines.append(f"\n  ⚠ GROUPTHINK: {gt.get('details', '')}")

    lines.append(f"\n  Memo Quality: {memo.get('memo_quality_score', '?')}/10")

    # Agent grades summary
    for ag in memo.get("agent_grades", []):
        lines.append(f"  {ag['agent']}: {ag.get('overall', '?')}/10")

    q_bank = synthesis.get("questions", {})
    b1 = q_bank.get("bucket_1_agent_questions", [])
    b2 = q_bank.get("bucket_2_standard_dd_gaps", [])
    lines.append(f"\n  Question Bank: {len(b1)} agent questions, {len(b2)} DD gaps identified")

    dd = synthesis.get("dd_summary", {})
    areas = dd.get("dd_areas", [])
    total_flags = sum(len(a.get("red_flags", [])) for a in areas)
    lines.append(f"  DD Summary: {len(areas)} areas covered, {total_flags} red flags")

    lines.append("=" * 60)
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# LONG-FORM DILIGENCE MEMO SYNTHESIS
# A textbook-depth document. Built from the roundtable outputs PLUS the raw data
# room text, in three scoped calls so each stays within the token budget while
# producing real depth. This is the most expensive output Harkness produces and
# is meant to be run when a deal clears the initial screen, not on every pass.
# ══════════════════════════════════════════════════════════════════════════════

LONGFORM_MODEL = "claude-opus-4-6"  # swap to an Opus string for max depth

_LONGFORM_RULES = """You are the lead author of Infinite Capital's long-form diligence memo on {company_name}. This is not a summary. It is a textbook on the company, written so a partner who reads it understands the business, the science, the market, and the risks as well as someone who spent a month on it.

Write in clean, dense, institutional prose. Specificity is everything: every claim carries a number, a name, a date, a mechanism, or a cited source from the data room. No filler, no marketing language, no em dashes. Where the data room is silent, say so and flag it as a gap rather than inventing. Prefer several substantial paragraphs per field over thin ones. You are condensing a full data room into the definitive reference document.

You have three inputs: the independent analyst positions, the resolved debate, and the raw data room text. Use the raw text for facts and figures; use the analysts and debate for judgment.

INDEPENDENT ANALYST POSITIONS:
{positions_text}

{debate_context}

RAW DATA ROOM TEXT (excerpt):
{raw_text}

{prior_context}

Return ONLY valid JSON (no markdown fences). Prose fields should be full multi-paragraph text. Use \\n\\n to separate paragraphs and lines beginning with "- " for bullets."""


_LF_PART_A = _LONGFORM_RULES + """

Produce this JSON for PART A (executive layer + framing):

{{
  "company_one_liner": "One sentence: what the company is.",
  "tldr": {{
    "what_it_is": "Two to three paragraphs in plain English: what the company does, how the product works, how it makes money, who buys it, and where it is today.",
    "recommendation": "One paragraph: INVEST (with position size) / PASS / NEEDS MORE DILIGENCE, the conviction level out of 10, and the core rationale.",
    "core_takeaways": ["6 to 8 of the most important things a partner must know, each a full specific sentence."],
    "key_flags": ["6 to 8 concrete risks or red flags, each specific enough to act on."],
    "investment_considerations": ["4 to 6 considerations that should drive the decision, each a full sentence."],
    "agent_takes": [{{ "agent": "agent name", "take": "That analyst's single sharpest conclusion, one or two sentences." }}]
  }},
  "company_overview": "Long. What they do in depth, the founding story and timeline, the current stage and traction, the business model mechanics, and what makes the company structurally interesting.",
  "industry_and_market": "Long. The industry structure and value chain, the demand drivers, TAM/SAM/SOM with explicit methodology and numbers, the sub-markets, and how the market is changing.",
  "niche_and_positioning": "Long. The specific wedge, the ideal customer, why this position is defensible or not, and how the company intends to expand from it."
}}"""


_LF_PART_B = _LONGFORM_RULES + """

Produce this JSON for PART B (technology and moat):

{{
  "the_science": "Long. The underlying scientific or engineering mechanism in real detail, why it works, what physical or technical principles it relies on, the state of validation (lab, pilot, production), and the specific evidence in the data room. Cite sources.",
  "technology_and_product": "Long. The product itself, the architecture, the roadmap and its realism given team and capital, the build-versus-buy decisions, and the single technical decision that most determines success.",
  "ip_and_defensibility": "Long. Patents (filed, granted, pending), trade secrets, data or process advantages, and an honest assessment of how durable the moat is and what could erode it.",
  "competition": "Long. Named competitors and adjacent players, a concrete comparison on the dimensions that matter, where this company wins and loses, and the most dangerous competitive threat."
}}"""


_LF_PART_C = _LONGFORM_RULES + """

Produce this JSON for PART C (business, financials, risk):

{{
  "business_model_and_unit_economics": "Long. Revenue model, pricing, contract structure, gross margin, CAC/LTV or the relevant equivalents, and what the unit economics look like at scale versus today.",
  "capex_and_capital_intensity": "Long. The capex required to reach scale, capital intensity of the model, the funding still needed beyond this round, and how that gets financed.",
  "scalability": "Long. Operational and manufacturing scalability, the binding bottlenecks, and what has to be true for the company to scale.",
  "financials": "Long. Current financials, burn and runway, projections and how credible they are, and the assumptions you are most skeptical of.",
  "team": "Long. Founders, key executives, board, and advisors by name with their relevant track records, plus the most important gaps in the team.",
  "regulatory_environment": "Long. The regulatory landscape, required approvals and timelines, export-control or ITAR exposure if relevant, and the biggest regulatory risk and tailwind.",
  "valuation_and_deal_terms": "Long. The round, valuation versus comps, instrument and terms, expected ownership, and Infinite Capital's structuring view.",
  "risks_and_mitigants": [{{ "risk": "specific risk", "severity": "Fatal/High/Medium/Low", "mitigant": "the realistic mitigant or why there is none", "our_view": "our honest assessment" }}],
  "scenario_and_returns": "Long. The downside, base, and upside scenarios with probabilities and return multiples, and the most likely exit paths and timing.",
  "adjacent_opportunities": "Long. The optionality and expansion vectors beyond the core, and how much they should factor into conviction today.",
  "open_questions": ["The most important unresolved diligence questions, each a full sentence."]
}}"""


def _run_longform_part(prompt_template, company, positions_text, debate_context,
                       raw_text, prior_context, max_tokens=8000):
    prompt = prompt_template.format(
        company_name=company,
        positions_text=positions_text,
        debate_context=debate_context or "ROUNDTABLE DEBATE: none recorded.",
        raw_text=raw_text[:38000],
        prior_context=prior_context or "",
    )
    raw = _call_claude(
        prompt,
        system="You are the lead author of an institutional long-form diligence memo. "
               "Write dense, specific, textbook-quality prose. No em dashes. Return only valid JSON.",
        max_tokens=max_tokens,
    )
    return _parse_json(raw, "_raw_longform")


def synthesize_longform(question, responses, deal_data, raw_text="",
                        debate_context="", prior_context="", round_num=1):
    """
    Build the long-form diligence memo content in three scoped calls.
    Returns a single merged dict of all sections.
    """
    positions_text = "\n\n".join(
        f"--- {r['name']} ({r.get('role','Unknown')}) ---\n{r['response']}"
        for r in responses
    )
    company = deal_data.get("company_name", "Unknown")

    print("\n  [Long-Form] Part A — executive layer and framing...")
    a = _run_longform_part(_LF_PART_A, company, positions_text, debate_context, raw_text, prior_context)
    print("  [Long-Form] Part B — technology and moat...")
    b = _run_longform_part(_LF_PART_B, company, positions_text, debate_context, raw_text, prior_context)
    print("  [Long-Form] Part C — business, financials, risk...")
    c = _run_longform_part(_LF_PART_C, company, positions_text, debate_context, raw_text, prior_context)

    merged = {}
    for part in (a, b, c):
        if isinstance(part, dict):
            merged.update(part)
    return merged


# ── Legacy compatibility shim ─────────────────────────────────────────────────
# Keep evaluate_round and format_grades_for_display so existing debate.py
# continues to work until we update it in the next step.

def evaluate_round(
    question: str,
    responses: list[dict],
    deal_data: dict,
    prior_context: str = "",
    round_num: int = 1,
    debate_context: str = "",
) -> dict:
    """
    Drop-in replacement for old evaluate_round.
    Now calls the full synthesize_memo pipeline.
    Returns the memo dict (which contains agent_grades for backward compat).
    """
    synthesis = synthesize_memo(question, responses, deal_data, prior_context, round_num, debate_context)
    # Attach full synthesis to memo dict for memo_writer to access
    memo = synthesis.get("memo", {})
    memo["_synthesis"] = synthesis
    # Backward compat fields
    memo["consensus_recommendation"] = memo.get("recommendation", {})
    memo["consensus_recommendation"]["summary"] = (
        memo.get("recommendation", {}).get("one_line", "")
    )
    memo["critical_gaps"] = [
        q["question"] for q in
        synthesis.get("questions", {}).get("bucket_1_agent_questions", [])[:5]
    ]
    memo["strongest_response"] = memo.get("strongest_agent", {})
    memo["weakest_response"] = memo.get("weakest_agent", {})
    return memo


def format_grades_for_display(grades: dict) -> str:
    """Backward-compat display function."""
    if "_synthesis" in grades:
        return format_memo_for_display(grades["_synthesis"])
    return "\n[Meta-Grader] Synthesis complete."
