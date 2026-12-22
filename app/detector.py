"""Rolling z-score baseline, plus incident grouping shared with the LSTM."""
import pandas as pd

def group(flags: pd.DataFrame, min_len: int = 3, gap: int = 10) -> list[dict]:
    """Turn per-point, per-metric True/False flags into incidents."""
    groups: list[list[int]] = []
    for i in (int(i) for i in flags.index[flags.any(axis=1)]):
        if groups and i - groups[-1][-1] <= gap:
            groups[-1].append(i)
        else:
            groups.append([i])
    return [
        {"start": g[0], "end": g[-1], "metrics": [c for c in flags.columns if flags.loc[g, c].any()]}
        for g in groups if len(g) >= min_len
    ]

def detect(df: pd.DataFrame, window: int = 120, threshold: float = 4.5) -> list[dict]:
    past = df.shift(1).rolling(window)  # past points only, so no look-ahead
    z = ((df - past.mean()) / past.std().clip(lower=1e-6)).abs()
    return group(z > threshold)
