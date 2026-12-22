from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.db import connect, init, queue
from app.detector import detect
from app.simulate import FAULTS, simulate

@asynccontextmanager
async def lifespan(app: FastAPI):
    init()
    yield

app = FastAPI(title="Incident Investigator", lifespan=lifespan)

@app.get("/scenarios")
def scenarios() -> list[str]:
    return list(FAULTS)

@app.get("/scenarios/{fault}")
def scenario(fault: str, seed: int = 0) -> dict:
    if fault not in FAULTS:
        raise HTTPException(404, "unknown scenario")
    df = simulate(fault, seed=seed)
    return {"metrics": df.round(2).to_dict("list"), "incidents": detect(df)}

@app.post("/jobs/{fault}", status_code=202)
def create_job(fault: str, seed: int = 0) -> dict:
    if fault not in FAULTS:
        raise HTTPException(404, "unknown scenario")
    with connect() as db:
        job = db.execute("INSERT INTO jobs (fault, seed) VALUES (%s, %s) RETURNING id", (fault, seed)).fetchone()
    queue.rpush("jobs", job["id"])
    return job

@app.get("/jobs/{job_id}")
def get_job(job_id: int) -> dict:
    with connect() as db:
        job = db.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone()
    if not job:
        raise HTTPException(404, "unknown job")
    return job
