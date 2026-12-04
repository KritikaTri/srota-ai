"""Retrieval-augmented generation over the SrotaAI record store.

Ask a natural-language question ("Are there reports of rash with metformin?")
and get an answer grounded in, and cited to, ingested records. Built on
LangChain (LCEL) with a Chroma vector database.

Optional extras: ``pip install -r requirements-rag.txt``. The core app does
not import this package, so it still runs without them.
"""
