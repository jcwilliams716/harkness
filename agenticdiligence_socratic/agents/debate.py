# agents/debate.py

import os
import json
from datetime import datetime
from agenticdiligence_socratic.agents.personas import create_socratic_agent
from agenticdiligence_socratic.utils.file_loader import load_files_from_directory
from agenticdiligence_socratic.agents.feedback_memory import get_recent_feedback, save_feedback
from fpdf import FPDF

# Utilities for memo export
OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Persistent memory store
MEMORY_FILE = os.path.join(OUTPUT_DIR, "thread_memory.json")
if os.path.exists(MEMORY_FILE):
    with open(MEMORY_FILE, "r") as f:
        thread_memory = json.load(f)
else:
    thread_memory = {}

class MemoPDF(FPDF):
    def header(self):
        self.set_font("Arial", 'B', 12)
        self.cell(0, 10, "Investment Debate Memo", ln=True, align="C")
        self.ln(10)

    def add_section(self, title, content):
        self.set_font("Arial", 'B', 12)
        self.cell(0, 10, title, ln=True)
        self.set_font("Arial", '', 11)
        self.multi_cell(0, 10, content)
        self.ln()

def save_thread_memory():
    with open(MEMORY_FILE, "w") as f:
        json.dump(thread_memory, f, indent=2)
    print("💾 Thread memory updated.")

def run_debate(question=None):
    print("\n🔥 Loading documents...")
    data_path = os.path.join(os.path.dirname(__file__), "../data")
    documents = load_files_from_directory(data_path)

    print(f"✅ Loaded {len(documents)} documents from {data_path}\n")

    if not question:
        question = input("🧠 What should the agents debate today?\n> ")
        if question.lower().strip() == "exit":
            return

    agents = create_socratic_agent(documents)

    round_num = 1
    while True:
        print(f"\n🎷 Round {round_num}: {question}\n")
        round_responses = []
        total_score = 0

        for name, agent in agents:
            print(f"\n{name} is responding...")
            try:
                prior_rounds = "\n\n".join(
                    f"{a}: {r['response']}\nFeedback: {r.get('feedback', 'N/A')}" for a, history in thread_memory.items() for r in history[-1:]
                )
                recent_feedback = get_recent_feedback(name, n=3)
                feedback_str = "\n".join([f"- {f['comment']} (Score: {f['score']})" for f in recent_feedback])
                prompt = (
                    f"{question}\n\n"
                    "You are participating in a multi-agent Socratic debate.\n"
                    f"{'Here is feedback you received previously:\n' + feedback_str if feedback_str else ''}\n\n"
                    "Here is what others have said so far:\n"
                    f"{prior_rounds}\n\n"
                    "Please respond with your own perspective, citing sources from uploaded documents where possible.\n"
                    "If quoting specific pages or sections, include document names and page numbers.\n"
                    "If referencing external knowledge, please cite factual sources or commonly accepted references."
                )

                response = agent.run(prompt)
            except Exception as e:
                response = f"⚠️ Error: {str(e)}"

            print(f"\n{name} says:\n{response}")

            comment_input = input(f"✍️ Optional feedback on {name}'s answer (or press ENTER to skip): ").strip()
            if comment_input:
                save_feedback(agent_name=name, question=question, comment=comment_input, score=score)
                print("💾 Feedback saved.")

            score_input = input(f"\n🗳️ {name} - Confidence Score (1-10): ")
            try:
                score = int(score_input)
                if score < 1 or score > 10:
                    raise ValueError()
            except:
                print("⚠️ Invalid score. Defaulting to 5.")
                score = 5

            round_responses.append({
                "name": name,
                "response": response.strip(),
                "score": score
            })
            total_score += score

            if name not in thread_memory:
                thread_memory[name] = []
            thread_memory[name].append({
                "response": response.strip(),
                "score": score
            })

        save_thread_memory()

        scores = [r["score"] for r in round_responses]
        consensus = round(sum(scores) / len(scores), 2)

        print("\n📊 Agent Scores:")
        for r in round_responses:
            print(f" - {r['name']}: {r['score']}/10")

        print(f"\n🧠 Consensus Confidence Score: {consensus}/10")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        md_file = os.path.join(OUTPUT_DIR, f"debate_round{round_num}_{timestamp}.md")
        pdf_file = os.path.join(OUTPUT_DIR, f"debate_round{round_num}_{timestamp}.pdf")

        with open(md_file, "w") as f:
            f.write(f"# 🧠 Investment Debate Memo\n\n")
            f.write(f"**Question:** {question}\n")
            f.write(f"**Date:** {timestamp}\n")
            f.write(f"**Consensus Confidence Score:** {consensus}/10\n\n")

            sections = {
                "First Impressions & Founder Analysis": ["The Scientist", "The Strategic VC", "The Contrarian"],
                "Market & Scalability": ["The Strategic VC", "The Growth Hacker", "The Deep Tech Evangelist"],
                "Technology & IP": ["The Scientist", "The Founder-Engineer", "The Policy Expert"],
                "Financial Model & Capital Plan": ["The Skeptical CFO", "The Operator"],
                "Regulatory & Ethics": ["The Policy Expert", "The Ethics Watchdog"],
                "Competitive Landscape": ["The Deal Historian", "The Contrarian"],
                "Team & Execution": ["The Operator", "The Founder-Engineer"],
                "Macro Tailwinds & External Forces": ["The Macroeconomist"],
                "Strategic Exit Options": ["The Deal Historian", "The Strategic VC"]
            }

            for section, roles in sections.items():
                f.write(f"## {section}\n\n")
                for r in round_responses:
                    if r["name"] in roles:
                        f.write(f"### {r['name']}\n")
                        f.write(f"**Confidence Score:** {r['score']}/10\n")
                        if r.get("feedback"):
                            f.write(f"**Feedback:** {r['feedback']}\n")
                        f.write(f"{r['response']}\n\n")

            f.write("---\n\n")
            f.write("## 🔍 Agent Commentary & Scores\n\n")
            for r in round_responses:
                f.write(f"- **{r['name']}**: {r['score']}/10\n")

        pdf = MemoPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.add_section("Question", question)
        pdf.add_section("Date", timestamp)
        pdf.add_section("Consensus Confidence Score", f"{consensus}/10")

        for section, roles in sections.items():
            section_content = ""
            for r in round_responses:
                if r["name"] in roles:
                    section_content += f"{r['name']} (Confidence: {r['score']}/10):\n{r['response']}\n"
                    if r.get("feedback"):
                        section_content += f"Feedback: {r['feedback']}\n"
                    section_content += "\n"
            pdf.add_section(section, section_content.strip())

        pdf.output(pdf_file)
        print(f"📄 PDF exported to {pdf_file}")

        next_input = input("\n💬 Enter a follow-up question, clarifying thesis, or press ENTER to continue debate. Type 'exit' to stop.\n> ").strip()
        if next_input.lower() == "exit":
            break
        elif next_input:
            question = next_input

        round_num += 1

if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else None
    run_debate(q)
