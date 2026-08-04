import asyncio
import os
import threading

from app.config import settings

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

VECTOR_DB_DIR = os.path.join(BASE_DIR, "vector_db")

# Canned context returned while SIMULATE_LLM is on, so the Strategist agent's
# retrieval step never depends on a live Ollama embeddings endpoint. Without
# this, aretrieve_context() would try to reach Ollama even in "simulate"
# mode and crash the workflow if Ollama isn't running locally.
SIMULATED_CONTEXT = (
    "[SIMULATED RAG CONTEXT] Our platform provides CRM automation, "
    "multi-agent workflow orchestration, and sales analytics for B2B "
    "sales teams. This is placeholder context returned because "
    "SIMULATE_LLM=True; disable it and configure Ollama to retrieve "
    "real company knowledge base content."
)

# Lazily initialized so importing this module never opens a connection to
# Chroma/Ollama unless retrieval is actually going to be used.
_retriever = None

# The Strategist agent now fires aretrieve_context() for multiple leads
# concurrently (via asyncio.gather), and each call is offloaded to a
# separate worker thread by asyncio.to_thread. Without a lock, several
# threads can see `_retriever is None` at the same time and race to
# construct their own Chroma client against the same on-disk
# persist_directory simultaneously -- Chroma's SQLite-backed tenant/db
# bootstrap isn't safe under that kind of concurrent first-init, and it
# surfaces as "Could not connect to tenant default_tenant". Double-checked
# locking here ensures the client is constructed exactly once, and every
# other thread just waits and reuses it.
_retriever_lock = threading.Lock()


def _get_retriever():
    global _retriever

    if _retriever is None:
        with _retriever_lock:
            if _retriever is None:
                from langchain_community.vectorstores import Chroma
                from langchain_ollama import OllamaEmbeddings

                embeddings = OllamaEmbeddings(model="nomic-embed-text")

                vector_db = Chroma(
                    persist_directory=VECTOR_DB_DIR,
                    embedding_function=embeddings,
                )

                _retriever = vector_db.as_retriever(
                    search_kwargs={
                        "k": 3
                    }
                )

    return _retriever


def retrieve_context(query: str) -> str:
    if settings.SIMULATE_LLM:
        return SIMULATED_CONTEXT

    docs = _get_retriever().invoke(query)

    return "\n\n".join(
        doc.page_content
        for doc in docs
    )


async def aretrieve_context(query: str) -> str:
    """
    Async wrapper around retrieve_context.

    The underlying Chroma/Ollama retriever call is synchronous and blocking
    (network + disk I/O). Running it directly inside an async agent's
    execute() coroutine would stall the event loop for every other request
    and websocket connection, so we offload it to a worker thread here.
    """

    if settings.SIMULATE_LLM:
        return SIMULATED_CONTEXT

    return await asyncio.to_thread(
        retrieve_context,
        query,
    )