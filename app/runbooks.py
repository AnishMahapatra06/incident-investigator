"""Runbook search: Gemini embeddings stored in pgvector."""
import os

from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.db import connect

load_dotenv()

RUNBOOKS = {
    "Bad deployment": "Errors and latency jump right after a release. New exceptions appear in logs. Action: roll back to the previous version, then debug the change.",
    "Memory leak": "Memory climbs steadily, garbage collection pauses grow, latency rises slowly. Action: restart instances one at a time, capture a heap dump, find unbounded caches.",
    "Traffic spike": "CPU and latency jump together with request rate; no new release. Action: scale out, enable rate limiting, check the source of traffic.",
    "Database slowdown": "Latency rises, slow query warnings and connection pool timeouts, CPU normal. Action: inspect slow queries, check indexes and pool size.",
    "Dependency outage": "Timeouts calling an external service, errors rise, CPU and memory normal. Action: enable circuit breaker and fallback, contact the provider.",
}

def embedder():
    return GoogleGenerativeAIEmbeddings(model=os.getenv("EMBED_MODEL", "models/gemini-embedding-001"))

def index() -> None:
    vectors = embedder().embed_documents(list(RUNBOOKS.values()))
    with connect() as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute("CREATE TABLE IF NOT EXISTS runbooks (title TEXT PRIMARY KEY, body TEXT, embedding vector)")
        for (title, body), vec in zip(RUNBOOKS.items(), vectors):
            db.execute("INSERT INTO runbooks VALUES (%s, %s, %s::vector) ON CONFLICT (title) DO UPDATE SET body=EXCLUDED.body, embedding=EXCLUDED.embedding", (title, body, str(vec)))

def search(query: str, k: int = 2) -> list[dict]:
    vec = str(embedder().embed_query(query))
    with connect() as db:
        return db.execute("SELECT title, body FROM runbooks ORDER BY embedding <=> %s::vector LIMIT %s", (vec, k)).fetchall()

if __name__ == "__main__":
    index()
    print("Indexed", len(RUNBOOKS), "runbooks")
    print("Test search:", [r["title"] for r in search("memory keeps growing")])
