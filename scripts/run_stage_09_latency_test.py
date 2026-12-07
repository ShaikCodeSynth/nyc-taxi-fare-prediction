"""Stage 09 - Latency test: one quote per HTTP request against the real API server.

Starts `uvicorn app.api:app` on the configured host/port, waits for /health, sends
warm-up requests, then 500 timed POST /quote requests (one at a time, like a booking
app), and stops the server. The Stage 01 target is one quote in under 100 ms.

Writes reports/tables/stage_09_latency.csv and logs/stage_09_latency_test.log.

Run from the project root (ds_env activated):
    python scripts/run_stage_09_latency_test.py
"""
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402

from nyc_taxi_fare.config import get_path, load_config  # noqa: E402
from nyc_taxi_fare.utils.logger import (  # noqa: E402
    banner, close_logger, end_banner, get_logger, log_kv, section, stage,
)

LOG_NAME = "stage_09_latency_test.log"
TABLE = "stage_09_latency.csv"
REQUESTS, WARMUP, SEED = 500, 20, 42
TOTAL_STAGES = 3


def trips(n: int, seed: int) -> list[dict]:
    """Random Manhattan-area trips at random March 2016 times (fixed seed)."""
    rng = np.random.default_rng(seed)
    return [{"pickup_latitude": 40.70 + rng.uniform(0, 0.10), "pickup_longitude": -74.01 + rng.uniform(0, 0.06),
             "dropoff_latitude": 40.70 + rng.uniform(0, 0.10), "dropoff_longitude": -74.01 + rng.uniform(0, 0.06),
             "pickup_datetime": f"2016-03-{rng.integers(1, 32):02d}T{rng.integers(0, 24):02d}:{rng.integers(0, 60):02d}:00"}
            for _ in range(n)]


def wait_for(url: str, timeout_s: float = 60) -> float:
    start = time.perf_counter()
    while time.perf_counter() - start < timeout_s:
        try:
            if requests.get(url, timeout=1).json().get("status") == "ok":
                return time.perf_counter() - start
        except requests.RequestException:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"server not ready after {timeout_s} s")


def main() -> int:
    start = time.perf_counter()
    cfg = load_config()
    api, target = cfg["deployment"]["api"], cfg["deployment"]["latency_ms_max"]
    base = f"http://{api['host']}:{api['port']}"
    log_file = get_path(cfg, "logs") / LOG_NAME
    log = get_logger("stage_09_latency", log_file, cfg["logging"]["level"])
    banner(log, "Stage 09 - API Latency Test", cfg["project"]["platform_name"])
    section(log, "Execution Metadata")
    log_kv(log, "Run Timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    log_kv(log, "Server", f"uvicorn app.api:app on {base}")
    log_kv(log, "Requests", f"{REQUESTS} timed + {WARMUP} warm-up, one at a time")

    stage(log, 1, TOTAL_STAGES, "Start Server")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.api:app", "--host", api["host"],
                               "--port", str(api["port"]), "--log-level", "warning"], cwd=PROJECT_ROOT)
    ok = True
    try:
        log_kv(log, "Start-up Time", f"{wait_for(base + '/health'):.1f} s (model loaded)")

        stage(log, 2, TOTAL_STAGES, "Timed Requests")
        session = requests.Session()                       # keep-alive, like a real client
        data = trips(REQUESTS + WARMUP, SEED)
        for body in data[:WARMUP]:
            session.post(base + "/quote", json=body, timeout=10)
        rows = []
        for body in data[WARMUP:]:
            t = time.perf_counter()
            r = session.post(base + "/quote", json=body, timeout=10)
            total = (time.perf_counter() - t) * 1000
            js = r.json()
            rows.append({"http_status": r.status_code, "quote_status": js.get("status"),
                         "total_ms": total, "server_ms": js.get("latency_ms")})
        df = pd.DataFrame(rows)
        bad = int((df.http_status != 200).sum())
        if bad:
            log.error(f"LAT-001: {bad} requests failed")
            ok = False
        summary = []
        for col, label in (("total_ms", "end-to-end (HTTP)"), ("server_ms", "inside the service")):
            p = np.percentile(df[col], [50, 95, 99])
            summary.append({"measure": label, "requests": len(df), "p50_ms": p[0], "p95_ms": p[1],
                            "p99_ms": p[2], "max_ms": df[col].max(), "target_ms": target,
                            "p95_meets_target": bool(p[1] < target)})
            log_kv(log, label, f"p50 {p[0]:.1f} ms | p95 {p[1]:.1f} ms | p99 {p[2]:.1f} ms | "
                               f"max {df[col].max():.1f} ms")
        log_kv(log, "Quote Statuses", ", ".join(f"{k} {v}" for k, v in df.quote_status.value_counts().items()))
        p95 = summary[0]["p95_ms"]
        log_kv(log, "Target", f"p95 {p95:.1f} ms < {target} ms: {'MET' if p95 < target else 'NOT MET'}")
        ok &= p95 < target
        out = get_path(cfg, "tables") / TABLE
        pd.DataFrame(summary).to_csv(out, index=False, float_format="%.6g")
        log_kv(log, "Table", out.relative_to(PROJECT_ROOT))
    except (RuntimeError, requests.RequestException) as exc:
        log.error(f"LAT-900: {exc}")
        ok = False
    finally:
        stage(log, 3, TOTAL_STAGES, "Stop Server")
        server.terminate()
        server.wait(timeout=20)
        log_kv(log, "Server", "stopped")

    end_banner(log, {"EXECUTION STATUS": "SUCCESS" if ok else "FAILED",
                     "DURATION": f"{time.perf_counter() - start:.1f} s",
                     "NEXT PIPELINE": "Stage 09 - Streamlit app",
                     "LOG FILE": log_file.relative_to(PROJECT_ROOT)})
    close_logger(log)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
