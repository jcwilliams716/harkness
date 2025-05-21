from langchain.agents import initialize_agent, AgentType
from langchain.chat_models import ChatOpenAI
from langchain.tools import Tool
from langchain.chains.question_answering import load_qa_chain
from langchain.vectorstores import FAISS
from langchain.embeddings import OpenAIEmbeddings
from langchain.docstore import InMemoryDocstore

def create_socratic_agent(documents):
    # Embed the documents
    embeddings = OpenAIEmbeddings()
    vectorstore = FAISS.from_documents(documents, embeddings)

    # QA Chain
    qa_chain = load_qa_chain(ChatOpenAI(temperature=0), chain_type="stuff")

    # Define a tool for the agent to use
    tools = [
        Tool(
            name="Document QA Tool",
            func=lambda q: qa_chain.run(input_documents=vectorstore.similarity_search(q), question=q),
            description="Use this tool to answer questions about uploaded documents."
        )
    ]

    # Create and return the agent
    agent = initialize_agent(
        tools, 
        ChatOpenAI(temperature=0), 
        agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
        verbose=True
    )
    return agent
