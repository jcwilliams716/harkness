import os
from agenticdiligence_socratic.utils.file_loader import load_files_from_directory
from agenticdiligence_socratic.agents.personas import create_socratic_agent

def main():
    print("🔥 Starting Agentic Diligence System...")

    # Path to your data directory
    data_path = os.path.join(os.path.dirname(__file__), "data")
    
    # Load documents
    print(f"📂 Loading documents from: {data_path}")
    documents = load_files_from_directory(data_path)
    
    # PREVIEW first 3 loaded documents
    for i, doc in enumerate(documents[:3]):
        print(f"\n--- Document {i+1} ---")
        print(doc.page_content[:1000])  # Show first 1000 characters

    print(f"\n✅ Loaded {len(documents)} documents.")
    for doc in documents:
        print(f"- {doc.metadata.get('source', 'Unknown Source')}")

    # Initialize and run agent
    print("\n🤖 Launching Socratic Agent...")
    agent = create_socratic_agent(documents)
    response = agent.run("What is Tesla’s outlook for 2025?")
    
    print("\n🔍 Agent Response:")
    print(response)

if __name__ == "__main__":
    main()
