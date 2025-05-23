# meta_grader.py

from langchain_openai import ChatOpenAI

llm = ChatOpenAI(model_name="gpt-4", temperature=0.3)

def evaluate_agent_responses(responses):
    prompt = """
You are the Meta-Agent Grader. You are reviewing responses from several expert agents participating in a Socratic investment debate.

Evaluate each response on the following dimensions:

1. **Clarity** – Is the argument clearly articulated?
2. **Sourcing** – Are the references reliable, relevant, and reputably sourced (e.g., academic papers, filings, top-tier firms)? Downgrade weak or unsourced claims.
3. **Analytical Depth** – Does the agent dig into assumptions, tradeoffs, and second-order effects?
4. **Role Alignment & Insightfulness** – Does the agent bring insights specific to their role (e.g., Macroeconomist, Scientist)? Are they providing original, differentiated thinking that reflects their unique perspective?

Also provide:
- A paragraph on the strongest response and why.
- A paragraph on any critical gaps, blind spots, or groupthink concerns.
- A consensus investment takeaway (pro or con).
- An overall memo quality score from 1–10.

**Team Structuring Recommendations:**
- If any agents are redundant or overlapping in insight, suggest merging or redefining roles.
- If any new agent perspectives are missing, propose a new agent profile (name + role + system prompt).
- If an agent is consistently underperforming or duplicative, suggest removing or reassigning them.
- Always justify structural changes based on value-add, distinctiveness, and debate quality.

Also provide a short paragraph on:
- The strongest response and why.
- Any critical gaps or groupthink issues.
- A consensus investment takeaway.
- An overall memo quality score from 1–10.
- Suggested feedback you (the user) should give each agent to improve future responses, particularly addressing gaps, sourcing issues, or weak role alignment.

Responses:
"""
    for r in responses:
        prompt += f"\n{name_header(r['name'])}:\n{r['response']}\n"

    result = llm.invoke(prompt)
    return result

def name_header(name):
    return name.replace("The ", "")
