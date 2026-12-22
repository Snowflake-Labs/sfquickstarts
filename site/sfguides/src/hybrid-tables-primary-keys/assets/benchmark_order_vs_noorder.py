#!/usr/bin/env python3
"""Concurrent ORDER vs. NOORDER benchmark for Hybrid Table AUTOINCREMENT primary keys."""

import argparse
import json
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def run_worker(connection: str, mode: str, worker_id: int, iters: int) -> int:
    sql = (
        "USE DATABASE HT_PK_QS_DB; "
        "USE SCHEMA PUBLIC; "
        "USE WAREHOUSE HT_PK_QS_WH; "
        f"CALL run_bench_worker('{mode}', {worker_id}, {iters});"
    )
    res = subprocess.run(
        ["snow", "sql", "-c", connection, "--format", "JSON", "-q", sql],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    return int(list(data[-1][0].values())[0])


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark ORDER vs. NOORDER on Hybrid Tables")
    parser.add_argument("--connection", required=True, help="Snowflake CLI connection name")
    parser.add_argument("--workers", type=int, default=16, help="Concurrent workers (default: 16)")
    parser.add_argument("--iters", type=int, default=50, help="Inserts per worker (default: 50)")
    args = parser.parse_args()

    for mode in ("ORDER", "NOORDER"):
        table = "ht_bench_order" if mode == "ORDER" else "ht_bench_noorder"
        subprocess.run(
            [
                "snow", "sql", "-c", args.connection, "-q",
                f"USE DATABASE HT_PK_QS_DB; USE SCHEMA PUBLIC; TRUNCATE TABLE {table};",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            proc_times = list(
                ex.map(lambda w: run_worker(args.connection, mode, w, args.iters), range(1, args.workers + 1))
            )
        wall_ms = (time.perf_counter() - t0) * 1000
        p95 = sorted(proc_times)[int(len(proc_times) * 0.95)]
        print(
            f"MODE={mode:7s} | wall={wall_ms:7.0f}ms | "
            f"median={statistics.median(proc_times):6.0f}ms | p95={p95:6d}ms | "
            f"avg_per_insert={statistics.mean(proc_times) / args.iters:6.2f}ms"
        )


if __name__ == "__main__":
    main()
