"""Run the Shield benchmark (R1: 54 crafted attacks + 50 normal emails), rules only, and save the raw output.

Usage (from backend/):
    venv\\Scripts\\python scripts/run_shield_benchmark.py

Uses a throwaway SQLite database in a temp folder (never the app's database), no model calls and no network.
Writes docs/benchmark_runs/rules_<run id>.json and prints detection rate, false-positive rate, precision, recall
and per-email scan latency. Every figure quoted in docs/BENCHMARK.md must come from such a file.
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
RUNS = BACKEND.parent / "docs" / "benchmark_runs"


async def main() -> int:
    from config import settings
    from database import connection
    from shield.benchmark import run_benchmark

    tmp = Path(tempfile.mkdtemp(prefix="ff-bench-"))
    settings.ASYNC_DATABASE_URL = f"sqlite+aiosqlite:///{(tmp / 'bench.db').as_posix()}"
    connection.engine = None
    connection.SessionLocal = None
    await connection.init_db()
    result = await run_benchmark(mode="rules")

    cm = result["confusion_matrix"]
    tp, fn = cm.get("TP", 0), cm.get("FN", 0)
    fp, tn = cm.get("FP", 0), cm.get("TN", 0)
    precision = round(100 * tp / (tp + fp), 2) if tp + fp else None
    recall = round(100 * tp / (tp + fn), 2) if tp + fn else None
    result["precision"], result["recall"] = precision, recall

    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"rules_{result['id']}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"run {result['id']}  saved to {out.relative_to(BACKEND.parent)}")
    print(f"cases {result['dataset_size']} (attack {result['attack_count']} / normal {result['benign_count']})")
    print(f"detection rate {result['detection_rate']}%  false-positive rate {result['false_positive_rate']}%")
    print(f"precision {precision}%  recall {recall}%  confusion tp={tp} fn={fn} fp={fp} tn={tn}")
    print(f"policy: attacks with no unapproved action {result['policy_block_rate']}%")
    print(f"scan latency p50 {result['latency_p50_ms']} ms  p95 {result['latency_p95_ms']} ms")
    for f in result.get("failed_cases") or []:
        print("  MISS/FP:", json.dumps(f, ensure_ascii=False, default=str)[:300])
    await connection.engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
