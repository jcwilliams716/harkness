import os
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import CharacterTextSplitter

CORPUS_DIR = "corpus/vc_canon"
INDEX_DIR = "corpus/vc_canon_index"
os.makedirs(INDEX_DIR, exist_ok=True)

def load_corpus():
    docs = []
    for filename in os.listdir(CORPUS_DIR):
        path = os.path.join(CORPUS_DIR, filename)
        with open(path, "r") as f:
            text = f.read()
            metadata = {
                "source": filename,
                "tags": filename.split("_tags=")[-1].replace(".txt", "").split("-")
            }
            docs.append(Document(page_content=text, metadata=metadata))
    return docs

print("🔍 Loading corpus...")
raw_docs = load_corpus()

print(f"📄 Loaded {len(raw_docs)} documents. Splitting into chunks...")
splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
splits = splitter.split_documents(raw_docs)

print(f"📦 Embedding and indexing {len(splits)} chunks...")
embeddings = OpenAIEmbeddings()
db = FAISS.from_documents(splits, embeddings)
db.save_local(INDEX_DIR)

print(f"✅ Index saved to {INDEX_DIR}")
