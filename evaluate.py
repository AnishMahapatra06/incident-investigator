"""36 incidents: 3 faults x 3 clue levels x 4 seeds. Safe to stop and rerun."""
import os
import asyncio
import json
import time
from pathlib import Path
from statistics import median

from psycopg.types.json import Jsonb

from app.agent import investigate
from app.db import connect, init
from app.lstm import detect_lstm
from app.mcp_server import query_metrics
from app.simulate import FAULTS, simulate

OUT = Path(os.getenv("EVAL_OUT", "eval_results.json"))
VARIANTS = ["clear", "misleading", "missing"]
RULE = {"error_rate": "bad_deploy", "memory": "memory_leak", "cpu": "traffic_spike"}

def rule(job_id: int) -> str:
    """Baseline without an LLM: blame whichever tell-tale metric moved most."""
    top = next(m["name"] for m in query_metrics(job_id)["metrics"] if m["name"] in RULE)
    return RULE[top]

def run_case(fault: str, variant: str, seed: int) -> dict:
    incidents = detect_lstm(simulate(fault, seed=seed))
    with connect() as db:
        job_id = db.execute("INSERT INTO jobs (fault, seed, variant, status, result) VALUES (%s,%s,%s,'done',%s) RETURNING id",
                            (fault, seed, variant, Jsonb({"lstm": incidents, "zscore": []}))).fetchone()["id"]
    if not incidents:
        return {"agent": "not_detected", "rule": "not_detected", "seconds": None}
    diagnosis = asyncio.run(investigate(job_id))
    return {"agent": diagnosis["root_cause"], "rule": rule(job_id), "seconds": diagnosis["seconds"]}

init()
done = json.loads(OUT.read_text()) if OUT.exists() else {}
for fault in FAULTS:
    for variant in VARIANTS:
        for seed in range(int(os.getenv("SEED_START", "200")), int(os.getenv("SEED_START", "200")) + 4):
            key = f"{fault}|{variant}|{seed}"
            if key in done:
                continue
            try:
                done[key] = run_case(fault, variant, seed)
            except Exception as exc:
                print(key, "ERROR (rerun later):", str(exc)[:200])
                time.sleep(60)
                continue
            OUT.write_text(json.dumps(done, indent=1))
            print(f"{len(done)}/36", key, "->", done[key]["agent"])
            time.sleep(10)  # stay under free-tier rate limits

print(f"\nCompleted {len(done)}/36")
for variant in VARIANTS + [""]:
    rows = [(k, v) for k, v in done.items() if not variant or f"|{variant}|" in k]
    for who in ("agent", "rule"):
        right = sum(v[who] == k.split("|")[0] for k, v in rows)
        print(f"{variant or 'ALL':11} {who:6} {right}/{len(rows)}")
times = [v["seconds"] for v in done.values() if v["seconds"]]
if times:
    print("median agent seconds:", median(times))
for k, v in done.items():
    if v["agent"] != k.split("|")[0]:
        print("wrong:", k, "->", v["agent"])
