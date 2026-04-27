# Harkness v2

A multi-agent Socratic roundtable for investment diligence, powered by Claude (Anthropic).

13 autonomous agents debate investment theses using uploaded deal documents, structured extraction mandates, cross-agent challenge protocols, and integrated meta-grading.

## What Changed from v1

Harkness v1 used OpenAI's GPT-4 via LangChain with shared RAG retrieval. The core problem was **undifferentiated agent responses** — every agent sounded the same because they all used the same model, temperature, tools, and retrieval pipeline.

### v2 Architectural Fixes

| Problem in v1 | Fix in v2 |
|---|---|
| Same model/temperature for all agents | Each agent has its own temperature (0.15–0.6) tuned to their role |
| Shared RAG returned same chunks to everyone | Pre-extraction step pulls structured deal data; each agent gets only their relevant fields |
| Generic system prompts ("assess the market") | Deeply specific prompts with mandatory output structure, extraction mandates, lane restrictions, and citation requirements |
| Agents didn't reference each other | Sequential invocation — later agents see all prior responses and must agree/challenge by name |
| Meta-grader existed but was never called | Integrated into every round with 5-dimensional scoring that auto-saves as feedback |
| LangChain + FAISS + OpenAI dependency chain | Pure Anthropic SDK + minimal Python deps. No LangChain |
| Image-only PDFs couldn't be loaded | 3-tier PDF loading: pypdf → pymupdf → OCR via tesseract |

### Agent Differentiation Strategy

Each agent has four mechanisms forcing unique output:

1. **Extraction Mandate** — A checklist of 5 specific data points the agent MUST pull from the docs. The Scientist extracts IP/patents; the CFO extracts unit economics; the Procurement Lead extracts pricing models.

2. **Lane Restrictions** — Each agent is FORBIDDEN from commenting outside their domain. The Scientist cannot discuss market size. The CFO cannot evaluate team quality. This prevents convergence.

3. **Structured Output Format** — Each agent has a unique output template. The Operator produces an Execution Risk Matrix. The Deal Historian produces Historical Analogs with named companies. The Contrarian produces a Bull Case Deconstruction.

4. **Cross-Agent References** — Agents respond sequentially. Each sees all prior responses and must either build on or challenge them by name. The Contrarian runs last and must directly attack other agents' claims.

## Setup

```bash
pip install -r requirements.txt

# Optional but recommended for image-only PDFs:
pip install pymupdf
# Tesseract must be installed for OCR fallback:
# macOS: brew install tesseract
# Ubuntu: sudo apt install tesseract-ocr

export ANTHROPIC_API_KEY="sk-ant-..."
```

## Usage

```bash
# Add deal documents to data/
cp your_cim.pdf your_deck.pptx your_model.xlsx data/

# Run interactive debate
python main.py

# Run with a specific question
python main.py "Should we invest in Acme Corp's Series B?"

# Run with custom data directory
python main.py "Should we invest?" ./deals/acme/
```

## Agents

| Agent | Role | Temp | Focus |
|---|---|---|---|
| The Scientist | Technical Feasibility & IP | 0.2 | Core tech, patents, scientific rigor |
| The Operator | Execution & Ops Risk | 0.3 | Hiring, ops complexity, milestones |
| The Strategic VC | Thesis & Pattern Match | 0.4 | TAM, timing, historical analogs |
| The Skeptical CFO | Financial Model & Unit Econ | 0.15 | Revenue, burn, margins, stress tests |
| The Founder-Engineer | Roadmap & Build Realism | 0.3 | Tech stack, timeline, team size |
| The Procurement Lead | Enterprise Buyer Lens | 0.3 | Would you buy this? Vendor risk |
| The Macroeconomist | Macro Environment & Cycles | 0.3 | Rates, policy, recession scenarios |
| The Policy Expert | Regulatory & Compliance | 0.2 | Approvals, regulatory risk/tailwind |
| The Growth Hacker | GTM & Distribution | 0.4 | Channels, CAC, retention, experiments |
| The Deal Historian | Historical Analogs | 0.5 | Named comps, base rates, outcomes |
| The Contrarian | Devil's Advocate | 0.6 | Attack bull case, find omissions |
| The Ethics Watchdog | Societal Impact & Risk | 0.3 | Externalities, reputational risk |
| The Deep Tech Evangelist | Visionary Upside | 0.6 | Dream scenario, moonshot parallels |

## Output

Each round produces:
- **Console output** with real-time agent responses and meta-grader scores
- **Markdown memo** organized by diligence section (not by agent) in `output/`
- **Meta-grader evaluation** with 5-dimensional per-agent scores, verdict, and structural recs
- **Feedback logs** in `feedback_logs/` that improve agent responses over time
- **Deal extraction JSON** in `output/deal_extraction.json` for reference

## Supported File Types

- PDF (.pdf) — CIMs, teasers, research reports (with OCR fallback for scanned docs)
- PowerPoint (.pptx) — pitch decks, presentations
- Word (.docx) — memos, term sheets
- Text/Markdown (.txt, .md) — notes, summaries

## Cost Estimate

Using `claude-sonnet-4-20250514` (default):
- 1 extraction call + 13 agents + 1 meta-grader = ~15 API calls per round
- Typical cost: ~$0.50–$2.00 per round depending on document size

## Project Structure

```
harkness_v2/
├── main.py                    # Entry point + CLI
├── requirements.txt
├── agents/
│   ├── personas.py            # 13 agent profiles with extraction mandates
│   ├── debate.py              # Debate orchestration engine
│   ├── meta_grader.py         # Meta-agent evaluation (5-dimensional)
│   └── feedback_memory.py     # Persistent per-agent feedback with trends
├── utils/
│   ├── file_loader.py         # 3-tier PDF loader + PPTX/DOCX/TXT
│   ├── extract.py             # Pre-extraction of structured deal data
│   └── memo_writer.py         # Structured memo generation
├── data/                      # Place deal documents here
├── output/                    # Generated memos + deal extraction JSON
└── feedback_logs/             # Agent feedback history (JSONL)
```
