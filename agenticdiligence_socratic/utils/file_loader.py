import os
from typing import List
from langchain_community.document_loaders import (
    PyPDFLoader,
    UnstructuredPowerPointLoader,
    UnstructuredFileLoader,
    UnstructuredPDFLoader
)

def load_files_from_directory(directory_path: str) -> List:
    documents = []
    for filename in os.listdir(directory_path):
        filepath = os.path.join(directory_path, filename)

        loader = None
        if filename.lower().endswith(".pdf"):
            try:
                loader = PyPDFLoader(filepath)
                docs = loader.load()
                if not any(doc.page_content.strip() for doc in docs):
                    raise ValueError("Empty output from PyPDFLoader, falling back to OCR")
            except Exception:
                print(f"[Fallback] Using OCR for {filename}")
                loader = UnstructuredPDFLoader(filepath, mode="elements")
                docs = loader.load()
        elif filename.lower().endswith((".docx", ".txt", ".md")):
            loader = UnstructuredFileLoader(filepath)
            docs = loader.load()
        elif filename.lower().endswith(".pptx"):
            loader = UnstructuredPowerPointLoader(filepath)
            docs = loader.load()
        else:
            print(f"Unsupported file format: {filename}")
            continue

        documents.extend(docs)

    return documents
