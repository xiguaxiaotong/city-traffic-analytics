"""独立第三实现：只用标准库重算某天的全城峰值小时与峰值流量。

不导入 cta 包，按 R1~R7 的规则顺序自己写一遍清洗，再按北京时间整点时段
聚合，最后与 outputs/peak_check.csv 中主链路的结果对比。用于交付前复现演练。
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "events.csv"
PEAK = ROOT / "outputs" / "peak_check.csv"

BJ = timezone(timedelta(hours=8))
W_START = datetime(2026, 8, 31, 16, 0, 0, tzinfo=timezone.utc)
W_END = datetime(2026, 9, 14, 16, 0, 0, tzinfo=timezone.utc)
VEH = {"car", "bus", "taxi", "truck", "bike"}
DIRS = {"inbound", "outbound"}
LANES = {"1", "2", "3"}
FB = ("segment_id", "detector_id", "vehicle_type", "lane_no", "event_time")


def parse_time(s: str):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-09-10")
    a = ap.parse_args()

    with RAW.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    print(f"独立实现读取 {len(rows):,} 行（仅标准库）")

    seen_id, seen_fb = set(), set()
    kept = []
    reasons = defaultdict(int)
    for r in rows:
        rid = (r["record_id"] or "").strip()
        seg = (r["segment_id"] or "").strip()
        det = (r["detector_id"] or "").strip()
        veh = (r["vehicle_type"] or "").strip().lower()
        lane = (r["lane_no"] or "").strip()
        tm = (r["event_time"] or "").strip()
        direc = (r["direction"] or "").strip().lower()
        ts = parse_time(tm)
        if ts is None:
            reasons["R1_BAD_TIME"] += 1; continue
        if not (W_START <= ts < W_END):
            reasons["R2_OUT_OF_WINDOW"] += 1; continue
        if veh not in VEH or direc not in DIRS or lane not in LANES:
            reasons["R3_BAD_TYPE"] += 1; continue
        if not seg:
            reasons["R4_NULL_SEGMENT"] += 1; continue
        if det.lower().startswith("sim-"):
            reasons["R5_SIM_DETECTOR"] += 1; continue
        if rid:
            if rid in seen_id:
                reasons["R6_DUP_RECORD_ID"] += 1; continue
            seen_id.add(rid)
        else:
            key = tuple((r[k] or "").strip() for k in FB)
            if key in seen_fb:
                reasons["R7_DUP_FALLBACK_KEY"] += 1; continue
            seen_fb.add(key)
        bj = ts.astimezone(BJ)
        kept.append((bj.strftime("%Y-%m-%d"), bj.hour, seg))
    print(f"保留 {len(kept):,} 行；隔离 {len(rows) - len(kept):,} 行；原因码 {dict(reasons)}")

    d = a.date
    by_hour = defaultdict(int)
    for day, hour, _ in kept:
        if day == d:
            by_hour[hour] += 1
    peak_hour = max(by_hour, key=by_hour.get)
    peak_flow = by_hour[peak_hour]
    print(f"{d} 全城峰值: {peak_hour:02d}:00 时段, 峰值流量 {peak_flow:,}")

    with PEAK.open(encoding="utf-8", newline="") as fh:
        main_row = next(r for r in csv.DictReader(fh) if r["event_date"] == d)
    mh, mf = int(main_row["peak_hour"]), int(main_row["peak_flow"])
    print(f"主链路 peak_check.csv: {mh:02d}:00 时段, 峰值流量 {mf:,}")
    ok = (peak_hour, peak_flow) == (mh, mf)
    print(f"结果一致: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
