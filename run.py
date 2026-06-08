"""
MLOps Batch Job — Rolling Mean Signal Pipeline
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(log_file: str) -> logging.Logger:
    logger = logging.getLogger("mlops_pipeline")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # File handler
    fh = logging.FileHandler(log_file, mode="w")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


# ---------------------------------------------------------------------------
# Config loading & validation
# ---------------------------------------------------------------------------

REQUIRED_CONFIG_FIELDS = {"seed", "window", "version"}


def load_config(config_path: str) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with path.open("r") as f:
        cfg = yaml.safe_load(f)

    if not isinstance(cfg, dict):
        raise ValueError("Config file is empty or not a valid YAML mapping.")

    missing = REQUIRED_CONFIG_FIELDS - cfg.keys()
    if missing:
        raise ValueError(f"Config missing required fields: {sorted(missing)}")

    if not isinstance(cfg["seed"], int):
        raise TypeError(f"Config 'seed' must be an integer, got {type(cfg['seed']).__name__}")
    if not isinstance(cfg["window"], int) or cfg["window"] < 1:
        raise ValueError(f"Config 'window' must be a positive integer, got {cfg['window']}")
    if not isinstance(cfg["version"], str):
        raise TypeError(f"Config 'version' must be a string, got {type(cfg['version']).__name__}")

    return cfg


# ---------------------------------------------------------------------------
# Dataset loading & validation
# ---------------------------------------------------------------------------

def load_dataset(input_path: str) -> pd.DataFrame:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    try:
        df = pd.read_csv(path)
    except Exception as exc:
        raise ValueError(f"Failed to parse CSV: {exc}") from exc

    if df.empty:
        raise ValueError("Input CSV is empty (no rows).")

    if "close" not in df.columns:
        raise ValueError(
            f"Required column 'close' missing. Found columns: {list(df.columns)}"
        )

    if df["close"].isnull().all():
        raise ValueError("Column 'close' contains only null values.")

    return df


# ---------------------------------------------------------------------------
# Signal computation
# ---------------------------------------------------------------------------

def compute_signals(df: pd.DataFrame, window: int) -> pd.DataFrame:
    df = df.copy()
    # Rolling mean; first (window-1) rows will be NaN — excluded from signal
    df["rolling_mean"] = df["close"].rolling(window=window, min_periods=window).mean()
    # Only assign signal where rolling_mean is defined
    valid = df["rolling_mean"].notna()
    df["signal"] = np.nan
    df.loc[valid, "signal"] = (df.loc[valid, "close"] > df.loc[valid, "rolling_mean"]).astype(int)
    return df


# ---------------------------------------------------------------------------
# Metrics output
# ---------------------------------------------------------------------------

def write_metrics(output_path: str, payload: dict) -> None:
    with open(output_path, "w") as f:
        json.dump(payload, f, indent=2)


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def run_pipeline(input_path: str, config_path: str, output_path: str, log_file: str) -> int:
    logger = setup_logging(log_file)
    start_time = time.monotonic()

    logger.info("=" * 60)
    logger.info("MLOps Pipeline — Job Start")
    logger.info("=" * 60)
    logger.info(f"Input  : {input_path}")
    logger.info(f"Config : {config_path}")
    logger.info(f"Output : {output_path}")
    logger.info(f"Log    : {log_file}")

    version = "unknown"

    try:
        # ── 1. Load & validate config ────────────────────────────────────
        logger.info("Step 1/4 — Loading config …")
        cfg = load_config(config_path)
        seed    = cfg["seed"]
        window  = cfg["window"]
        version = cfg["version"]
        logger.info(f"  Config OK | version={version} | seed={seed} | window={window}")

        # Set global random seed for reproducibility
        np.random.seed(seed)
        logger.debug(f"  numpy random seed set to {seed}")

        # ── 2. Load & validate dataset ───────────────────────────────────
        logger.info("Step 2/4 — Loading dataset …")
        df = load_dataset(input_path)
        rows_loaded = len(df)
        logger.info(f"  Dataset OK | rows={rows_loaded} | columns={list(df.columns)}")
        logger.debug(f"  close stats: min={df['close'].min():.4f}  max={df['close'].max():.4f}  "
                     f"mean={df['close'].mean():.4f}")

        # ── 3. Compute rolling mean ──────────────────────────────────────
        logger.info(f"Step 3/4 — Computing rolling mean (window={window}) …")
        df = compute_signals(df, window)
        valid_rows = df["signal"].notna().sum()
        skipped    = rows_loaded - valid_rows
        logger.info(f"  Rolling mean computed | valid signal rows={valid_rows} | "
                    f"skipped (NaN warmup)={skipped}")

        # ── 4. Compute metrics ───────────────────────────────────────────
        logger.info("Step 4/4 — Computing metrics …")
        signal_series = df["signal"].dropna()
        rows_processed = int(valid_rows)
        signal_rate    = float(round(signal_series.mean(), 4))

        latency_ms = int(round((time.monotonic() - start_time) * 1000))

        logger.info(f"  rows_processed = {rows_processed}")
        logger.info(f"  signal_rate    = {signal_rate}")
        logger.info(f"  latency_ms     = {latency_ms}")

        metrics = {
            "version":        version,
            "rows_processed": rows_processed,
            "metric":         "signal_rate",
            "value":          signal_rate,
            "latency_ms":     latency_ms,
            "seed":           seed,
            "status":         "success",
        }

        write_metrics(output_path, metrics)
        logger.info(f"Metrics written to {output_path}")

    except Exception as exc:
        latency_ms = int(round((time.monotonic() - start_time) * 1000))
        logger.error(f"Pipeline failed: {exc}", exc_info=True)

        error_metrics = {
            "version":       version,
            "status":        "error",
            "error_message": str(exc),
            "latency_ms":    latency_ms,
        }
        write_metrics(output_path, error_metrics)
        logger.error(f"Error metrics written to {output_path}")

        logger.info("=" * 60)
        logger.info("MLOps Pipeline — Job End  [FAILED]")
        logger.info("=" * 60)
        return 1

    # ── Print final metrics to stdout ────────────────────────────────────
    print(json.dumps(metrics, indent=2))

    logger.info("=" * 60)
    logger.info("MLOps Pipeline — Job End  [SUCCESS]")
    logger.info("=" * 60)
    return 0


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MLOps Batch Job — Rolling Mean Signal Pipeline"
    )
    parser.add_argument("--input",    required=True, help="Path to input CSV (OHLCV data)")
    parser.add_argument("--config",   required=True, help="Path to YAML config file")
    parser.add_argument("--output",   required=True, help="Path to write metrics JSON")
    parser.add_argument("--log-file", required=True, dest="log_file",
                        help="Path to write log file")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    exit_code = run_pipeline(
        input_path  = args.input,
        config_path = args.config,
        output_path = args.output,
        log_file    = args.log_file,
    )
    sys.exit(exit_code)