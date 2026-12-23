import os

import psycopg
import redis
from psycopg.rows import dict_row

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://app:app@127.0.0.1:5433/incidents")
queue = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"), decode_responses=True)

def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)

def init() -> None:
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id SERIAL PRIMARY KEY, fault TEXT NOT NULL, seed INT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued', result JSONB, error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
        for column in ("diagnosis JSONB", "agent_error TEXT", "decision TEXT", "variant TEXT NOT NULL DEFAULT 'clear'"):
            db.execute(f"ALTER TABLE jobs ADD COLUMN IF NOT EXISTS {column}")
