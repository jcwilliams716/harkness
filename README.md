# Harkness

A multi-agent socratic roundtable debate tool for supplementary investment diligence. 

13 unique autonomous agents debate investment theses using uploaded documents, RAG, and proprietary canonical venture wisdom.

### Features
- Role-specific agents: PhD, VC Dealmaker, CFO, Contrarian, Visionary, Skeptic, etc
- Socratic multi-round agentic debate, user can guide debate via follow-up prompts
- Meta-agent "Manager" grades insightfulness, source reliability, role-specific knowledge and provides direct feedback for persistent iterative  learning
- Auto-generated Markdown + PDF diligence memos
- Source citations and document tagging
- Feedback memory + meta-agent grading
- Corpus of canonical VC wisdom (Paul Graham, Naval, etc.)

### How to Run
Harkness: Multi-agent investment diligence system. python -m agenticdiligence_socratic.agents.debate "Should we invest in XYZ?"

### Feedback & Training
Feedback is stored per-agent and improves response quality over time via a meta-agent grader.
Meta-agent evaluates responses on the following dimensions: Clarity, Sourcing, Analytical Depth, Role Alignment, Insightfulness
Meta-agent provides user with:
- The strongest response and why.
- Any critical gaps or groupthink issues.
- A consensus investment takeaway.
- An overall memo quality score from 1–10.
- Suggestions for agent improvements or feedback you would provide to agents.
- Recommendations for any changes to the team structure: should any agents be retired, roles rewritten, or new roles proposed?
