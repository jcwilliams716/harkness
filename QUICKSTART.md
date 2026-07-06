# Harkness v2 — Quickstart

## 1. Prerequisites

**Python 3.10+** — check with:
```bash
python3 --version
```
If you don't have it: https://www.python.org/downloads/

**Anthropic API key** — get one at https://console.anthropic.com/settings/keys

**Tesseract** (optional, for scanned/image-only PDFs):
```bash
# macOS
brew install tesseract

# Ubuntu/Debian
sudo apt install tesseract-ocr

# Windows — download installer from https://github.com/UB-Mannheim/tesseract/wiki
```

---

## 2. Install

Unzip the project and install dependencies:

```bash
unzip harkness_v2.zip
cd harkness_v2
pip install -r requirements.txt
```

---

## 3. Set your API key

**Option A — Export in terminal (resets when you close the terminal):**
```bash
# macOS / Linux
export ANTHROPIC_API_KEY="sk-ant-api03-YOUR-KEY-HERE"

# Windows (PowerShell)
$env:ANTHROPIC_API_KEY = "sk-ant-api03-YOUR-KEY-HERE"

# Windows (CMD)
set ANTHROPIC_API_KEY=sk-ant-api03-YOUR-KEY-HERE
```

**Option B — .env file (persists across sessions):**
Create a file called `.env` in the harkness_v2 folder:
```
ANTHROPIC_API_KEY=sk-ant-api03-YOUR-KEY-HERE
```
Then load it before running:
```bash
# macOS / Linux
source .env && python main.py

# Or install python-dotenv and it loads automatically
pip install python-dotenv
```

**Option C — Shell profile (always available):**
Add the export line to your `~/.zshrc` (macOS) or `~/.bashrc` (Linux):
```bash
echo 'export ANTHROPIC_API_KEY="sk-ant-api03-YOUR-KEY-HERE"' >> ~/.zshrc
source ~/.zshrc
```

---

## 4. Add deal documents

The `data/` folder is inside the project — put your deal docs there:

```
harkness_v2/
├── data/                  <-- PUT YOUR DOCS HERE
│   ├── Company_CIM.pdf
│   ├── Pitch_Deck.pptx
│   ├── Financial_Model.docx
│   └── Notes.txt
├── main.py
├── agents/
├── utils/
└── ...
```

```bash
# Example: copy files into data/
cp ~/Downloads/AcmeCorp_CIM.pdf harkness_v2/data/
cp ~/Downloads/AcmeCorp_Deck.pptx harkness_v2/data/
```

Supported formats: `.pdf`, `.pptx`, `.docx`, `.txt`, `.md`

Image-only PDFs (scanned docs, designed decks) are handled automatically via OCR if tesseract is installed.

---

## 5. Run

```bash
cd harkness_v2

# Interactive — prompts you for a question
python main.py

# With a question
python main.py "Should we invest in Acme Corp's Series B?"

# With a question + custom data directory
python main.py "Should we invest?" ~/deals/acme/
```

---

## 6. What happens

1. Documents are loaded and parsed (with OCR fallback for image PDFs)
2. Claude extracts structured deal data (company, financials, team, market, etc.)
3. 13 agents analyze the deal sequentially — each sees prior agents' responses
4. The Contrarian runs last and challenges everyone by name
5. Meta-grader scores all agents on 5 dimensions
6. A structured memo is saved to `output/`
7. You're prompted for follow-up questions or to exit

---

## 7. Output files

After each round, check `output/` for:
- `harkness_memo_CompanyName_YYYYMMDD_HHMM_R1.md` — full diligence memo
- `deal_extraction.json` — structured deal data extracted from your docs

Feedback logs accumulate in `feedback_logs/` and improve agent responses over time.

---

## Troubleshooting

**"No module named 'anthropic'"** — run `pip install -r requirements.txt`

**"ANTHROPIC_API_KEY not set"** — see step 3 above

**PDFs loading 0 sections** — install tesseract for OCR (step 1)

**"Rate limit exceeded"** — you're hitting Anthropic's API rate limits. Wait a minute and retry, or use a paid tier.
