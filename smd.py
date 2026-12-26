"""LSTM autoencoder vs z-score on the Server Machine Dataset (detection only)."""
from pathlib import Path

import numpy as np
import torch
from torch import nn

from app.lstm import WINDOW, Autoencoder

DATA = Path.home() / "Downloads" / "OmniAnomaly" / "ServerMachineDataset"
MACHINES = ["machine-1-1", "machine-2-1", "machine-3-1"]


def load(folder: str, name: str) -> np.ndarray:
    return np.loadtxt(DATA / folder / f"{name}.txt", delimiter=",", dtype=np.float32)


def windows(x: np.ndarray, stride: int = 1) -> torch.Tensor:
    view = np.lib.stride_tricks.sliding_window_view(x, WINDOW, axis=0)[::stride]
    return torch.from_numpy(view.transpose(0, 2, 1).copy())


def lstm_scores(train_x: np.ndarray, *sets: np.ndarray) -> list[np.ndarray]:
    torch.manual_seed(0)
    model = Autoencoder(features=train_x.shape[1], hidden=64, latent=8)
    opt = torch.optim.Adam(model.parameters(), lr=0.005)
    x = windows(train_x, stride=5)
    for epoch in range(15):
        total = 0.0
        for idx in torch.randperm(len(x)).split(128):
            loss = nn.functional.mse_loss(model(x[idx]), x[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        print(f"  epoch {epoch + 1}/15  loss {total / len(x):.4f}")
    model.eval()
    out = []
    with torch.no_grad():
        for data in sets:
            errs = [((model(b)[:, -1] - b[:, -1]) ** 2).mean(1) for b in windows(data).split(1024)]
            out.append(torch.cat(errs).numpy())
    return out


def z_scores(train_x: np.ndarray, *sets: np.ndarray) -> list[np.ndarray]:
    mean, std = train_x.mean(0), np.maximum(train_x.std(0), 0.01)
    return [(((d - mean) / std) ** 2).mean(1)[WINDOW - 1:] for d in sets]


def segments(flags: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.concatenate([[0], flags.astype(int), [0]])))
    return list(zip(edges[::2], edges[1::2]))


def evaluate(flags: np.ndarray, truth: np.ndarray) -> str:
    hit = (flags & truth).sum()
    precision = hit / max(flags.sum(), 1)
    recall = hit / max(truth.sum(), 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-9)
    events = segments(truth)
    found = sum(flags[a:b].any() for a, b in events)
    false_alarms = sum(not truth[a:b].any() for a, b in segments(flags))
    return (f"precision {precision:.2f}  recall {recall:.2f}  F1 {f1:.2f}  "
            f"events {found}/{len(events)}  false-alarm episodes {false_alarms}")


if __name__ == "__main__":
    for name in MACHINES:
        print(name)
        train_all, test = load("train", name), load("test", name)
        truth = load("test_label", name).astype(bool)[WINDOW - 1:]
        cut = int(len(train_all) * 0.8)  # last 20% of training sets the threshold
        fit, held_out = train_all[:cut], train_all[cut:]
        for label, scorer in [("zscore", z_scores), ("lstm", lstm_scores)]:
            calm, scores = scorer(fit, held_out, test)
            flags = scores > np.quantile(calm, 0.995)
            print(f"  {label:6} {evaluate(flags, truth)}")
