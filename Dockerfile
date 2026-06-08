# ── Base image ──────────────────────────────────────────────────────────────
FROM python:3.9-slim

# ── Working directory ────────────────────────────────────────────────────────
WORKDIR /app

# ── Install Python deps (cached layer) ──────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Copy application code and data ──────────────────────────────────────────
COPY run.py       .
COPY config.yaml  .
COPY data.csv     .

# ── Default command ──────────────────────────────────────────────────────────
# Runs the pipeline with bundled files; outputs to /app (container filesystem).
# Override any arg by appending to `docker run`: e.g.
#   docker run --rm -v $(pwd)/out:/app mlops-task --output /app/metrics.json
CMD ["python", "run.py", \
     "--input",    "data.csv", \
     "--config",   "config.yaml", \
     "--output",   "metrics.json", \
     "--log-file", "run.log"]