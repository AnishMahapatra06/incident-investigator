# Incident Investigator

Detects anomalies in server metrics, has an LLM agent investigate the likely cause, and asks a human to approve or reject the proposed fix. All metrics, logs and deployments are **simulated**.

**Live demo:** http://172.198.141.166 (limited to 20 runs a day)

![Dashboard](docs/dashboard.png)

## How it works

1. An LSTM autoencoder flags unusual periods (a rolling z-score is the baseline).
2. The API queues a job in Redis; a worker runs detection and stores it in Postgres.
3. A LangGraph agent (Gemini) investigates through an MCP server: metrics, logs, recent deploys and runbook search (pgvector).
4. A React dashboard shows the charts, evidence and proposed fix. Approval is recorded only; nothing is executed.

## Results

**Detection** (60 faulty runs, 20 per fault)

| | z-score | LSTM |
|---|---|---|
| Faults found | 40 | 60 |
| Memory leaks found | 0/20 | 20/20 |
| False alarms | 0 | 7 |

**Diagnosis** (36 incidents, seeds 300-303)

| Clues | Prompt v1 | Prompt v2 | Metric-only rule |
|---|---|---|---|
| Clear | 12/12 | 12/12 | 12/12 |
| Misleading | 5/12 | 7/12 | 12/12 |
| Missing | 10/12 | 12/12 | 12/12 |
| **Total** | **27/36** | **31/36** | **36/36** |

Median v2 diagnosis time: 18.6 s. Model: gemini-3.5-flash-lite. An earlier v1 run on seeds 200-203 scored 31/36.

Estimated cost: about $0.0026 per incident at paid-tier list prices (one run: 4,060 input and 539 output tokens; embeddings excluded).

**Real data** (Server Machine Dataset, detection only, `smd.py`)

| Machine | Detector | F1 | Events found | False-alarm episodes |
|---|---|---|---|---|
| 1-1 | z-score | 0.38 | 8/8 | 73 |
| 1-1 | LSTM | 0.51 | 8/8 | 184 |
| 2-1 | z-score | 0.18 | 12/13 | 79 |
| 2-1 | LSTM | 0.13 | 12/13 | 77 |
| 3-1 | z-score | 0.06 | 4/4 | 441 |
| 3-1 | LSTM | 0.22 | 4/4 | 674 |

F1 is point-wise, without point adjustment. Thresholds come from training data only. The LSTM is not clearly better, and false alarms are too high for real alerting. The live demo uses simulated data.

## What the results mean

- A simple rule beats the agent here, because each fault moves a different metric and the misleading clues only affect logs and deploys.
- The agent over-blames recent deployments. Both prompts got all 4 misleading traffic spikes wrong.
- v2's gain is 4 cases, within what could be run-to-run variation.

## Other limitations

- Simulated data with a simple repeating load pattern; three fault types.
- The LSTM can stay alarmed briefly after recovery and can list metrics that had no fault.

## Run with Docker

Put `GEMINI_API_KEY=...` in a `.env` file, then:

    docker compose --profile full up -d --build
    docker compose --profile full run --rm worker python -m app.runbooks

Open http://localhost:8080.

## Run for development

    python -m venv .venv          # then activate it
    pip install -r requirements.txt
    docker compose up -d          # Postgres and Redis
    python -m app.lstm            # train
    python -m app.runbooks        # index runbooks
    python -m uvicorn app.main:app --reload
    python -m app.worker          # second terminal
    cd web && npm install && npm run dev   # third terminal, http://localhost:5173

Other commands: `python -m pytest`, `python compare.py`, `python evaluate.py`.
