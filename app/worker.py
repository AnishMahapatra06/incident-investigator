"""Takes job ids from Redis, runs both detectors, saves results to Postgres."""
import asyncio

from psycopg.types.json import Jsonb

from app.agent import investigate
from app.db import connect, init, queue
from app.detector import detect
from app.lstm import detect_lstm
from app.simulate import simulate

def run(job_id: int) -> None:
    with connect() as db:
        job = db.execute("UPDATE jobs SET status='running' WHERE id=%s RETURNING *", (job_id,)).fetchone()
        if not job:
            return
        try:
            df = simulate(job["fault"], seed=job["seed"])
            result = {"zscore": detect(df), "lstm": detect_lstm(df)}
            db.execute("UPDATE jobs SET status='done', result=%s WHERE id=%s", (Jsonb(result), job_id))
            if result["lstm"]:
                try:
                    asyncio.run(investigate(job_id))
                except Exception as exc:
                    db.execute("UPDATE jobs SET agent_error=%s WHERE id=%s", (str(exc)[:500], job_id))
        except Exception as exc:
            db.execute("UPDATE jobs SET status='failed', error=%s WHERE id=%s", (str(exc), job_id))

if __name__ == "__main__":
    init()
    print("Worker waiting for jobs...")
    while True:
        item = queue.blpop("jobs", timeout=1)
        if item:
            run(int(item[1]))
            print("finished job", item[1])
