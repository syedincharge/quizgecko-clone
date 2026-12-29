import sys

from quizgecko.ingestion.pipeline import DEFAULT_WORKSPACE
from quizgecko.rag.retriever import retrieve

question = sys.argv[1] if len(sys.argv) > 1 else "Who is the Prsident of US in 2024?"

for chunk in retrieve(question, DEFAULT_WORKSPACE):
    print(f"\n--- {chunk.metadata['filename']} ---\n{chunk.page_content[:300]}")
