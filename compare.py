"""Compare both detectors on 20 runs of each fault. Faults cover points 400-459."""
from app.detector import detect
from app.lstm import detect_lstm
from app.simulate import FAULTS, simulate

for name, fn in [("zscore", detect), ("lstm", detect_lstm)]:
    for fault in FAULTS:
        found = false_alarms = covered = 0
        for seed in range(20):
            incidents = fn(simulate(fault, seed=seed))
            hits = [i for i in incidents if i["start"] <= 459 and i["end"] >= 400]
            found += bool(hits)
            false_alarms += len(incidents) - len(hits)
            covered += len({p for i in hits for p in range(i["start"], i["end"] + 1) if 400 <= p <= 459})
        print(f"{name:7} {fault:14} found {found}/20  coverage {covered / 1200:.0%}  false alarms {false_alarms}")
