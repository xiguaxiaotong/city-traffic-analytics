"""性能对照：三维流量聚合的向量化写法 vs 逐行 Python 循环。

结论写进 docs/evidence/perf_aggregate.txt，用于详细设计文档里的算法取舍。
"""
from __future__ import annotations

import csv
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "outputs" / "clean_events.csv"


def main() -> None:
    df = pd.read_csv(CLEAN, dtype=str, encoding="utf-8")
    print(f"输入 {len(df):,} 行（clean_events.csv）")

    t = time.perf_counter()
    vec = df.groupby(["event_date", "hour_slot", "segment_id"], observed=True).size()
    t_vec = time.perf_counter() - t

    t = time.perf_counter()
    loop: dict[tuple, int] = defaultdict(int)
    with CLEAN.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            loop[(r["event_date"], r["hour_slot"], r["segment_id"])] += 1
    t_loop = time.perf_counter() - t

    ok = dict(vec) == dict(loop) and len(vec) == len(loop)
    print(f"向量化 groupby size : {t_vec:.2f}s  组数 {len(vec):,}")
    print(f"逐行 Python 循环    : {t_loop:.2f}s  组数 {len(loop):,}")
    print(f"结果一致: {ok}  |  加速比 {t_loop / t_vec:.1f}x")


if __name__ == "__main__":
    main()
