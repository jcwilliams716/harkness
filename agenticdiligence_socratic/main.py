import os
from agenticdiligence_socratic.utils.file_loader import load_files_from_directory
from agenticdiligence_socratic.agents.personas import create_socratic_agent

def main():
    print("🔥 Starting Agentic Diligence System...")

    # Load documents from /data
    data_path = os.path.join(os.path.dirname(__file__), "data")
    print(f"📂 Loading documents from: {data_path}")
    documents = load_files_from_directory(data_path)

    # Preview a few docs
    for i, doc in enumerate(documents[:3]):
        print(f"\n--- Document {i+1} ---\n{doc.page_content[:1000]}")

    print(f"\n✅ Loaded {len(documents)} documents.")
    for doc in documents:
        print(f"- {doc.metadata.get('source', 'Unknown Source')}")

    # Create and run the Socratic agent
    print("\n🤖 Launching Socratic Agent...")
    agent = create_socratic_agent(documents)

    question = "What is Tesla’s 2025 business outlook?"
    print(f"\n🧠 Asking: {question}")
    answer = agent.run(question)

    print("\n📝 Agent Response:\n")
    print(answer)

if __name__ == "__main__":
    main()
