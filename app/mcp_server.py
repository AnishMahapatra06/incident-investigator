"""MCP tools. They take a job id, so the agent never sees the true fault name."""
from mcp.server.fastmcp import FastMCP

from app import runbooks
from app.db import connect
from app.simulate import simulate

mcp = FastMCP("incident-tools")

def load(job_id: int) -> dict:
    with connect() as db:
        job = db.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone()
    if not job or job["status"] != "done" or not job["result"]["lstm"]:
        raise ValueError("job has no detected incident")
    job["incident"] = max(job["result"]["lstm"], key=lambda i: i["end"] - i["start"])
    return job

@mcp.tool()
def query_metrics(job_id: int) -> dict:
    """Metrics during the incident compared with before, most abnormal first."""
    job = load(job_id)
    df = simulate(job["fault"], seed=job["seed"])
    start, end = job["incident"]["start"], job["incident"]["end"]
    before, during = df.iloc[max(0, start - 200):start], df.iloc[start:end + 1]
    shift = (during.mean() - before.mean()) / before.std()
    order = shift.abs().sort_values(ascending=False).index
    return {"start_minute": start, "end_minute": end, "metrics": [
        {"name": m, "before": round(float(before[m].mean()), 2), "during": round(float(during[m].mean()), 2), "shift_in_std": round(float(shift[m]), 1)}
        for m in order]}

LOGS = {
    "bad_deploy": ["ERROR NullPointerException in PaymentHandler", "ERROR HTTP 500 on /checkout"],
    "memory_leak": ["WARN GC pause 850ms", "WARN heap usage high after full GC", "INFO session cache size still growing"],
    "traffic_spike": ["WARN request queue length 900", "INFO requests per second 4x normal"],
}

@mcp.tool()
def read_logs(job_id: int) -> list[str]:
    """Application log lines from the incident window."""
    job = load(job_id)
    t = job["incident"]["start"]
    clues = LOGS[job["fault"]]
    if job["variant"] == "missing":
        clues = []  # the telling log lines never arrived
    elif job["variant"] == "misleading":
        red_herring = "traffic_spike" if job["fault"] != "traffic_spike" else "memory_leak"
        clues = clues[:1] + LOGS[red_herring][:1]
    lines = ["INFO health check ok"] + clues + ["INFO nightly backup finished"]
    return [f"minute {t + 2 * i}: {line}" for i, line in enumerate(lines)]

@mcp.tool()
def recent_deploys(job_id: int) -> list[dict]:
    """Deployments before the incident."""
    job = load(job_id)
    suspicious = job["fault"] == "bad_deploy" or job["variant"] == "misleading"
    minute = job["incident"]["start"] - 2 if suspicious else 60
    return [{"minute": minute, "service": "checkout-api", "change": "release v2.4"}]

@mcp.tool()
def search_runbooks(query: str) -> list[dict]:
    """Find runbooks matching a description of symptoms."""
    return runbooks.search(query)

if __name__ == "__main__":
    mcp.run()
