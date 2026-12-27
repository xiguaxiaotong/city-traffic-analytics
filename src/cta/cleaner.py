"""清洗器：按 R1~R7 顺序短路判定，命中即入隔离区并记录首个原因码。"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .dedupe import duplicate_masks
from .schema import (
    COL_DATE,
    COL_HOUR,
    COL_REASON,
    COL_TIME_BJ,
    COL_TIME_UTC,
    RAW_COLUMNS,
    REASON_ORDER,
    RULE_ORDER,
    SIM_DETECTOR_PREFIX,
    VALID_DIRECTIONS,
    VALID_LANES,
    VALID_VEHICLE_TYPES,
    WINDOW_END_UTC,
    WINDOW_START_UTC,
    BEIJING_TZ,
)


class SchemaError(ValueError):
    """输入表缺少必需列或列类型不符合约定。"""


class EmptyInputError(ValueError):
    """输入为空文件或零行。"""


@dataclass
class CleanResult:
    clean: pd.DataFrame
    quarantine: pd.DataFrame
    stats: dict


def clean_events(df_raw: pd.DataFrame) -> CleanResult:
    """清洗过车记录表，返回干净表、隔离区表与统计信息。

    约束：行数守恒（rows_in = rows_clean + rows_quarantined），
    且隔离区每行只有一个原因码（首个命中）。
    """
    missing = [c for c in RAW_COLUMNS if c not in df_raw.columns]
    if missing:
        raise SchemaError(f"缺少必需列: {missing}")

    df = df_raw[list(RAW_COLUMNS)].astype(str).copy()
    rows_in = len(df)
    rejects: list[pd.DataFrame] = []

    def reject(mask: pd.Series, code: str) -> None:
        """把命中行移到隔离区，并从工作表中删除（随后重新连续编号）。"""
        nonlocal df
        mask = mask.reindex(df.index, fill_value=False).astype(bool)
        if mask.any():
            q = df.loc[mask].copy()
            q[COL_REASON] = code
            rejects.append(q)
        df = df[~mask].copy().reset_index(drop=True)

    # R1 时间可解析性
    parsed = pd.to_datetime(df["event_time"], format="ISO8601", utc=True, errors="coerce")
    reject(parsed.isna(), "R1_BAD_TIME")

    # R2 统计窗口（北京时间左闭右开，等价 UTC 边界）
    parsed = pd.to_datetime(df["event_time"], format="ISO8601", utc=True, errors="coerce")
    reject((parsed < WINDOW_START_UTC) | (parsed >= WINDOW_END_UTC), "R2_OUT_OF_WINDOW")

    # R3 车型 / 方向 / 车道白名单（strip + lower 归一）
    veh = df["vehicle_type"].str.strip().str.lower()
    direc = df["direction"].str.strip().str.lower()
    lane = df["lane_no"].str.strip()
    reject(
        ~veh.isin(VALID_VEHICLE_TYPES) | ~direc.isin(VALID_DIRECTIONS) | ~lane.isin(VALID_LANES),
        "R3_BAD_TYPE",
    )

    # R4 路段编号为空
    reject(df["segment_id"].str.strip().eq(""), "R4_NULL_SEGMENT")

    # R5 仿真检测器流量
    reject(df["detector_id"].str.strip().str.lower().str.startswith(SIM_DETECTOR_PREFIX),
           "R5_SIM_DETECTOR")

    # R6 / R7 分两次算掩码，避免同一轮内 drop_duplicates 的索引语义混淆
    # BUG-002：上一轮 reject 已 reset_index，此处必须用当前 df 重新计算
    dup_id, dup_fb = duplicate_masks(df)
    reject(dup_id, "R6_DUP_RECORD_ID")
    dup_id2, dup_fb2 = duplicate_masks(df)
    reject(dup_fb2, "R7_DUP_FALLBACK_KEY")

    # ---- 派生列：北京时间自然日与整点时段 -------------------------------
    df[COL_TIME_UTC] = pd.to_datetime(df["event_time"], format="ISO8601", utc=True)
    df[COL_TIME_BJ] = df[COL_TIME_UTC].dt.tz_convert(BEIJING_TZ)
    df[COL_DATE] = df[COL_TIME_BJ].dt.strftime("%Y-%m-%d")
    df[COL_HOUR] = df[COL_TIME_BJ].dt.hour.astype("int64")

    quarantine = (pd.concat(rejects, ignore_index=True) if rejects
                  else pd.DataFrame(columns=[*RAW_COLUMNS, COL_REASON]))
    if COL_REASON in quarantine.columns and len(quarantine):
        quarantine = quarantine[[*RAW_COLUMNS, COL_REASON]]

    by_reason = {c: int((quarantine[COL_REASON] == c).sum()) for c in REASON_ORDER}
    rows_clean, rows_q = len(df), len(quarantine)
    assert rows_in == rows_clean + rows_q, "行数守恒被破坏"
    assert set(quarantine[COL_REASON].unique()).issubset(set(RULE_ORDER))

    stats = {
        "rows_in": rows_in,
        "rows_clean": rows_clean,
        "rows_quarantined": rows_q,
        "by_reason": by_reason,
        "valid_ratio": round(rows_clean / rows_in, 6) if rows_in else 0.0,
        "duplicate_ratio": round((by_reason["R6_DUP_RECORD_ID"] + by_reason["R7_DUP_FALLBACK_KEY"]) / rows_in, 6) if rows_in else 0.0,
        "rule_order": list(RULE_ORDER),
    }
    return CleanResult(clean=df, quarantine=quarantine, stats=stats)
