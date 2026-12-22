"""Simulated metrics with injected faults whose root cause is known."""
import numpy as np
import pandas as pd

BASE = {"cpu": 35.0, "memory": 50.0, "latency_ms": 120.0, "error_rate": 0.5}
LOAD = {"cpu": 0.20, "memory": 0.08, "latency_ms": 0.15, "error_rate": 0.10}  # how strongly each follows load
FAULTS = {
    "bad_deploy": {"error_rate": 6.0, "latency_ms": 150.0},
    "memory_leak": {"memory": 35.0, "latency_ms": 60.0},
    "traffic_spike": {"cpu": 45.0, "latency_ms": 200.0},
}

def simulate(fault: str | None, n: int = 600, start: int = 400, length: int = 60, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    load = np.sin(2 * np.pi * np.arange(n) / 100 + rng.uniform(0, 2 * np.pi))  # shared traffic cycle
    df = pd.DataFrame({k: v * (1 + LOAD[k] * load) + rng.normal(0, v * 0.02, n) for k, v in BASE.items()})
    for metric, jump in FAULTS.get(fault, {}).items():
        ramp = np.linspace(0.3, 1.0, length) if fault == "memory_leak" else np.ones(length)
        df.loc[start:start + length - 1, metric] += jump * ramp
    return df