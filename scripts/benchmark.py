"""Synthetic-only local measurements; no claim of model/token savings."""

import json
import os
from pathlib import Path
import platform
import statistics
import tempfile
import time

from local_memory_bridge.store import Vault

with tempfile.TemporaryDirectory() as directory:
    with Vault(Path(directory), os.urandom(32)) as vault:
        start = time.perf_counter()
        with vault.transaction():
            for i in range(10000):
                vault.save("benchmark", f"Synthetic fixture item{i} group{i % 100}")
        build = time.perf_counter() - start
        durations = []
        for i in range(100):
            start = time.perf_counter()
            assert vault.search("benchmark", f"item{i * 97}")
            durations.append((time.perf_counter() - start) * 1000)
        report = {
            "records": 10000,
            "queries": 100,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "insert_seconds": round(build, 3),
            "search_median_ms": round(statistics.median(durations), 3),
            "search_p95_ms": round(sorted(durations)[94], 3),
            "synthetic_data_only": True,
            "token_savings_measured": False,
        }
        (Path(__file__).resolve().parents[1] / "docs/benchmark.json").write_text(
            json.dumps(report, indent=2), encoding="utf8"
        )
        print(json.dumps(report, indent=2))
