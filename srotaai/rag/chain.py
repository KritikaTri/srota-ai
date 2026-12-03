"""LangChain (LCEL) retrieval chain: question -> retrieve -> grounded answer."""
from __future__ import annotations

import os
from typing import Any

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda, RunnableParallel, RunnablePassthrough

SYSTEM_PROMPT = """You are a pharmacovigilance assistant for SrotaAI.
Answer the question using ONLY the numbered reports below. Cite the report
numbers you used like [123]. If the reports do not answer the question, say so
plainly. These are unverified social-media and spontaneous-report excerpts: do
not state or imply that a drug caused an event, and do not give medical advice."""

PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "Question: {question}\n\nReports:\n{context}"),
])


def format_docs(docs: list[Document]) -> str:
    return "\n\n".join(
        f"[{d.metadata.get('record_id')}] ({d.metadata.get('source', '?')}) {d.page_content}"
        for d in docs
    )


def get_llm() -> BaseChatModel | None:
    """A chat model if one is configured, else None (extractive mode).

    SROTAAI_RAG_LLM=openai plus OPENAI_API_KEY enables ChatOpenAI. Nothing is
    sent anywhere unless you opt in.
    """
    if os.getenv("SROTAAI_RAG_LLM", "").lower() != "openai" or not os.getenv("OPENAI_API_KEY"):
        return None
    try:
        from langchain_openai import ChatOpenAI
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("SROTAAI_RAG_LLM=openai needs `pip install langchain-openai`.") from exc
    return ChatOpenAI(model=os.getenv("SROTAAI_RAG_MODEL", "gpt-4o-mini"), temperature=0)


def _extractive(inputs: dict[str, Any]) -> str:
    docs: list[Document] = inputs["docs"]
    if not docs:
        return "No matching reports were found."
    lines = [f"[{d.metadata.get('record_id')}] {d.page_content[:240].strip()}" for d in docs[:3]]
    return "No LLM is configured, so these are the closest reports (no generated summary):\n" + "\n".join(lines)


def build_chain(retriever: Runnable, llm: BaseChatModel | None) -> Runnable:
    """Returns a runnable: question (str) -> {"question", "docs", "answer"}."""
    retrieve = RunnableParallel(docs=retriever, question=RunnablePassthrough())
    if llm is None:
        generate: Runnable = RunnableLambda(_extractive)
    else:
        generate = (
            RunnableLambda(lambda x: {"context": format_docs(x["docs"]), "question": x["question"]})
            | PROMPT | llm | StrOutputParser()
        )
    return retrieve | RunnablePassthrough.assign(answer=generate)
