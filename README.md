# MLOps Batch Job — Rolling Mean Signal Pipeline

A minimal, production-style MLOps batch job that loads OHLCV data, computes a
rolling-mean signal, and emits structured metrics + detailed logs.  
Fully Dockerized and deterministic (seed-controlled).

---

## Repository structure

```
.
├── run.py           # Main pipeline script
├── config.yaml      # Job configuration (seed, window, version)
├── data.csv         # 10 000-row OHLCV dataset
├── requirements.txt # Python dependencies
├── Dockerfile       # Container definition
├── metrics.json     # Sample output — successful run
├── run.log          # Sample log   — successful run
└── README.md
```

---

## Local run

### Prerequisites

- Python 3.9+
- pip

### Install dependencies

```bash
pip install -r requirements.txt
```

### Run the pipeline

```bash
python run.py \
  --input    data.csv \
  --config   config.yaml \
  --output   metrics.json \
  --log-file run.log
```

The final metrics JSON is printed to **stdout** and also written to `metrics.json`.  
Detailed step-by-step logs are written to `run.log`.

---

## Docker build & run

### Build

```bash
docker build -t mlops-task .
```

### Run

```bash
docker run --rm mlops-task
```

- `data.csv` and `config.yaml` are bundled inside the image.
- `metrics.json` and `run.log` are written to `/app/` inside the container.
- Final metrics JSON is printed to **stdout**.
- Exit code `0` on success, non-zero on failure.

### Retrieve output files from the container (optional)

```bash
# Run with a mounted output directory
docker run --rm \
  -v "$(pwd)/output:/app/output" \
  mlops-task \
  python run.py \
    --input    data.csv \
    --config   config.yaml \
    --output   output/metrics.json \
    --log-file output/run.log
```

---

## Configuration (`config.yaml`)

| Field     | Type   | Description                                  |
|-----------|--------|----------------------------------------------|
| `seed`    | int    | Random seed for reproducibility              |
| `window`  | int    | Rolling mean window size (rows)              |
| `version` | string | Pipeline version tag written to metrics JSON |

---

## Signal logic

| Condition                        | Signal |
|----------------------------------|--------|
| `close > rolling_mean`           | `1`    |
| `close <= rolling_mean`          | `0`    |
| First `window-1` rows (NaN warm-up) | excluded from `rows_processed` and `signal_rate` |

---

## Output format

### Success (`metrics.json`)

```json
{
  "version": "v1",
  "rows_processed": 9996,
  "metric": "signal_rate",
  "value": 0.499,
  "latency_ms": 34,
  "seed": 42,
  "status": "success"
}
```

### Error

```json
{
  "version": "v1",
  "status": "error",
  "error_message": "Description of what went wrong",
  "latency_ms": 5
}
```

> `metrics.json` is always written — even on failure — so downstream monitors
> can detect and alert on errors.

---

## Validated error cases

| Scenario                          | Behaviour                                  |
|-----------------------------------|--------------------------------------------|
| Missing `--input` file            | Error metrics written, exit 1              |
| Invalid / unparseable CSV         | Error metrics written, exit 1              |
| Empty CSV                         | Error metrics written, exit 1              |
| Missing `close` column            | Error metrics written, exit 1              |
| Missing config file               | Error metrics written, exit 1              |
| Missing required config fields    | Error metrics written, exit 1              |
| Wrong types in config             | Error metrics written, exit 1              |