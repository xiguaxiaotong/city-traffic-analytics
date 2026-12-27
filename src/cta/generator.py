"""合成城市路网过车记录生成器（受控脏数据注入）。

设计目标
--------
1. 确定性：同一 seed 在任何机器上生成逐字节相同的 CSV（sha256 可校验）。
2. 可解释：路段权重、双峰时段权重、周末因子、车型占比都是显式参数，便于心算核对。
3. 可验证：每类脏数据的注入条数写入 injection_manifest.json，
   清洗后各原因码的计数必须与之逐项相等（见 tests/test_generator.py）。

注意：生成的是合成数据，不含任何真实车牌、卡口或个人轨迹，符合任务书
“涉及个人或敏感信息的题目使用合成或获准且脱敏的数据”的要求。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .schema import (
    BEIJING_TZ,
    COL_TIME_UTC,
    N_HOUR_SLOTS,
    RAW_COLUMNS,
    SIM_DETECTOR_PREFIX,
    VALID_DIRECTIONS,
    VALID_LANES,
    VALID_VEHICLE_TYPES,
    WINDOW_START_BJ,
)

START_DATE_BJ = WINDOW_START_BJ.date()  # 2026-09-01
N_DAYS = 14
#: 泊松总强度（不含仿真检测器行）：决定全量数据规模，约 25 万条基础记录。
BASE_FLOW = 252_000

#: 24 小时时段权重（北京时间），呈早晚双峰：08 点、18 点为全天高点。
HOUR_WEIGHTS = np.array([
    0.10, 0.06, 0.05, 0.05, 0.06, 0.15, 0.55, 1.60,
    2.80, 2.40, 1.60, 1.50, 1.70, 1.60, 1.55, 1.70,
    2.20, 2.90, 3.20, 2.70, 1.70, 1.10, 0.60, 0.25,
])
HOUR_WEIGHTS = HOUR_WEIGHTS / HOUR_WEIGHTS.sum()

#: 车型占比（car / bus / taxi / truck / bike）。
VEHICLE_P = np.array([0.62, 0.08, 0.15, 0.09, 0.06])
#: 星期因子（2026-09-01 为周二）：周五、周六出行量更高。
WEEKDAY_FACTOR = {0: 0.94, 1: 0.96, 2: 1.00, 3: 1.02, 4: 1.12, 5: 1.10, 6: 0.86}

BAD_TYPE_POOL = ["suv", "van", "train", "pedestrian", "unknown"]
#: 均无法按 ISO-8601 解析（注意不能放 "2026-09-01 08:00:00" 这类可解析的裸时间）
BAD_TIME_POOL = ["", "N/A", "not-a-timestamp", "2026-13-45T25:61:00Z", "yesterday"]
OOW_TIME_POOL = ["2026-09-18T03:21:00Z", "2026-09-14T16:00:01Z", "2026-08-28T23:59:59Z"]


@dataclass(frozen=True)
class GenConfig:
    seed: int = 20261012
    n_segments: int = 40
    days: int = N_DAYS
    sims: int = 60
    dup_record_id_rate: float = 0.020
    fallback_dup_rate: float = 0.005
    null_segment_rate: float = 0.006
    bad_type_rate: float = 0.008
    bad_time_rate: float = 0.010
    out_of_window_rate: float = 0.004


def _hex_ids(rng: np.random.Generator, n: int, length: int = 12) -> list[str]:
    """批量生成定长十六进制 ID（确定性、无碰撞风险可忽略）。"""
    if n == 0:
        return []
    buf = rng.integers(0, 16, size=(n, length), dtype=np.int64)
    return ["".join(f"{d:x}" for d in row) for row in buf]


def _unit_weights(cfg: GenConfig, rng: np.random.Generator) -> np.ndarray:
    """构造 day × hour × segment 三维的泊松强度（归一化后乘以 BASE_FLOW）。"""
    # 路段权重：主干道通行能力大，用 Beta 分布拉开差距后归一化。
    road = np.clip(rng.beta(1.6, 3.0, size=cfg.n_segments), 0.05, None)
    road = road / road.sum()
    day = np.array([
        WEEKDAY_FACTOR[(START_DATE_BJ + timedelta(days=d)).weekday()] for d in range(cfg.days)
    ])
    day[9] *= 1.18  # 2026-09-10 模拟一次大型活动带来的出行尖峰
    day = day / day.sum()
    # 小参数（测试/演练）按路段数等比缩小数据规模，默认 40 条路段时为满量。
    scale = min(1.0, cfg.n_segments / 40)
    lam = BASE_FLOW * scale * day[:, None, None] * HOUR_WEIGHTS[None, :, None] * road[None, None, :]
    return lam


def _sim_rows(cfg: GenConfig, rng: np.random.Generator) -> list[tuple]:
    """仿真检测器：凌晨高频 car 记录，进入隔离区 R5。"""
    rows: list[tuple] = []
    for s in range(cfg.sims):
        did = f"{SIM_DETECTOR_PREFIX}{s:04x}{'dead' if s % 2 else 'beef'}"
        seg = f"RD-{(s % cfg.n_segments) + 1:03d}"
        start_day = int(rng.integers(0, cfg.days - 2))
        for d in range(start_day, min(start_day + 3, cfg.days)):
            sec = 2 * 3600 + int(rng.integers(0, 600))
            n_ev = int(rng.integers(40, 110))
            for _ in range(n_ev):
                bj = datetime(START_DATE_BJ.year, START_DATE_BJ.month, START_DATE_BJ.day,
                              tzinfo=BEIJING_TZ) + timedelta(days=d, seconds=sec)
                rows.append((seg, did, "car", "1", bj.astimezone(timezone.utc), "inbound"))
                sec += int(rng.integers(15, 50))
                if sec >= 86400:
                    break
    return rows


def generate_events(cfg: GenConfig) -> tuple[pd.DataFrame, dict]:
    """生成原始过车记录表（含脏数据）与注入清单。"""
    rng = np.random.default_rng(cfg.seed)
    lam = _unit_weights(cfg, rng)
    counts = rng.poisson(lam).astype(np.int64)          # (days, 24, segments)
    n = int(counts.sum())

    # 用 repeat 把每个 (day, hour, segment) 单元展开成逐条记录，避免 Python 循环。
    d_idx, h_idx, s_idx = np.nonzero(counts)
    reps = counts[d_idx, h_idx, s_idx]
    day = np.repeat(d_idx, reps)
    hour = np.repeat(h_idx, reps)
    seg_i = np.repeat(s_idx, reps)

    second_of_day = hour * 3600 + rng.integers(0, 3600, size=n)
    epoch0 = datetime(2026, 8, 31, 16, 0, 0, tzinfo=timezone.utc).timestamp()  # = 09-01 00:00 北京
    ts = pd.to_datetime(epoch0 + day * 86400 + second_of_day, unit="s", utc=True)

    veh = rng.choice(VALID_VEHICLE_TYPES, size=n, p=VEHICLE_P)
    lanes = rng.choice(VALID_LANES, size=n, p=[0.42, 0.36, 0.22])
    direc = rng.choice(VALID_DIRECTIONS, size=n, p=[0.51, 0.49])
    # 每条路段固定 2 台检测器，按路段序号与车道分配。
    detector_no = (seg_i * 2 + (rng.integers(0, 2, size=n))).astype(str)
    detectors = np.array([f"DT-{int(v):04d}" for v in detector_no])

    df = pd.DataFrame({
        "segment_id": np.array([f"RD-{i + 1:03d}" for i in range(cfg.n_segments)])[seg_i],
        "detector_id": detectors,
        "vehicle_type": veh,
        "lane_no": lanes,
        COL_TIME_UTC: ts,
        "direction": direc,
    })
    base_n = len(df)

    sim = _sim_rows(cfg, rng)
    if sim:
        sim_df = pd.DataFrame(sim, columns=["segment_id", "detector_id", "vehicle_type",
                                            "lane_no", COL_TIME_UTC, "direction"])
        sim_df[COL_TIME_UTC] = pd.to_datetime(sim_df[COL_TIME_UTC], utc=True)
        df = pd.concat([df, sim_df], ignore_index=True)
    sim_n = len(df) - base_n

    n_all = len(df)
    ids = [f"r{h}" for h in _hex_ids(rng, n_all, 12)]
    df.insert(0, "record_id", ids)
    df["event_time"] = df[COL_TIME_UTC].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df = df[list(RAW_COLUMNS)].astype(str)

    # ---- 受控脏数据注入：只在非仿真行上互不重叠地选行 --------------------
    # 仿真行会在 R5 被整行剔除，若在仿真行上注入重复/缺字段，这些行到不了
    # R6/R7，注入清单就无法与清洗计数逐项对账（对应缺陷 BUG-005 的教训）。
    non_sim = ~df["detector_id"].str.lower().str.startswith(SIM_DETECTOR_PREFIX).to_numpy()
    perm = rng.permutation(np.nonzero(non_sim)[0])
    sizes = {
        "R1_BAD_TIME": int(n_all * cfg.bad_time_rate),
        "R2_OUT_OF_WINDOW": int(n_all * cfg.out_of_window_rate),
        "R3_BAD_TYPE": int(n_all * cfg.bad_type_rate),
        "R4_NULL_SEGMENT": int(n_all * cfg.null_segment_rate),
        "R6_DUP_RECORD_ID": int(n_all * cfg.dup_record_id_rate),
        "R7_DUP_FALLBACK_KEY": int(n_all * cfg.fallback_dup_rate),
    }
    # R7 必须从「五元组在整表中唯一」的行里选，否则复制出来的行会与原本就
    # 同秒、同路段、同检测器、同车型、同车道的其他记录自然碰撞，
    # 使清洗计数大于注入清单（小参数下实测会多出 3 行）。
    from .dedupe import FALLBACK_KEY
    unique_fb = ~df.duplicated(subset=list(FALLBACK_KEY), keep=False).to_numpy()
    fb_pool = np.intersect1d(np.nonzero(non_sim)[0], np.nonzero(unique_fb)[0])
    fb_perm = rng.permutation(fb_pool)
    cuts: dict[str, np.ndarray] = {}
    cuts["R7_DUP_FALLBACK_KEY"] = fb_perm[:sizes["R7_DUP_FALLBACK_KEY"]]
    used = set(cuts["R7_DUP_FALLBACK_KEY"].tolist())
    rest = np.array([i for i in perm if i not in used], dtype=np.int64)
    pos = 0
    for k, s in sizes.items():
        if k == "R7_DUP_FALLBACK_KEY":
            continue
        cuts[k] = rest[pos:pos + s]
        pos += s

    extra = df.iloc[cuts["R6_DUP_RECORD_ID"]].copy()          # 重复上报：整行复制
    df.iloc[cuts["R3_BAD_TYPE"], df.columns.get_loc("vehicle_type")] = rng.choice(
        BAD_TYPE_POOL, size=sizes["R3_BAD_TYPE"])
    df.iloc[cuts["R1_BAD_TIME"], df.columns.get_loc("event_time")] = rng.choice(
        BAD_TIME_POOL, size=sizes["R1_BAD_TIME"])
    df.iloc[cuts["R2_OUT_OF_WINDOW"], df.columns.get_loc("event_time")] = rng.choice(
        OOW_TIME_POOL, size=sizes["R2_OUT_OF_WINDOW"])
    df.iloc[cuts["R4_NULL_SEGMENT"], df.columns.get_loc("segment_id")] = ""
    # record_id 缺失：原行与副本都为空，五元组相同 → 应折叠为 1 条
    fb_idx = cuts["R7_DUP_FALLBACK_KEY"]
    df.iloc[fb_idx, df.columns.get_loc("record_id")] = ""
    fb_copy = df.iloc[fb_idx].copy()

    out = pd.concat([df, extra, fb_copy], ignore_index=True)
    # 打乱到达顺序，模拟真实卡口上报的乱序与重试
    out = out.iloc[rng.permutation(len(out))].reset_index(drop=True)

    manifest = {
        "seed": cfg.seed,
        "config": cfg.__dict__,
        "base_records": int(base_n),
        "sim_records": int(sim_n),
        "injections": {k: int(v) for k, v in sizes.items()},
        "total_rows": int(len(out)),
    }
    return out, manifest


def write_dataset(out_dir: Path, cfg: GenConfig = GenConfig()) -> dict:
    """生成并落盘 events.csv + injection_manifest.json，返回校验摘要。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df, manifest = generate_events(cfg)
    csv_path = out_dir / "events.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8", lineterminator="\n")
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    manifest["sha256"] = digest
    manifest["file_bytes"] = csv_path.stat().st_size
    (out_dir / "injection_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
