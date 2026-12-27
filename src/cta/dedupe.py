"""两级去重判据：D1 按 record_id，D2 空 record_id 按业务五元组回退判重。"""
from __future__ import annotations

import pandas as pd

#: D2 回退键：record_id 为空时用这五列判定“同一条过车记录”的重复上报。
FALLBACK_KEY: tuple[str, ...] = (
    "segment_id", "detector_id", "vehicle_type", "lane_no", "event_time",
)


def duplicate_masks(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """返回 (D1 重复掩码, D2 重复掩码)，两个掩码互斥。

    D1: record_id 非空且该 ID 之前已出现过（保留首条）。
    D2: record_id 为空，且五元组之前已出现过（保留首条）。
    空 record_id 的行绝不参与 D1，否则三个不同路段的空 ID 会被错误合并。
    """
    has_id = df["record_id"].ne("")
    dup_id = has_id & df.duplicated(subset=["record_id"], keep="first")
    dup_fb = (~has_id) & df.duplicated(subset=list(FALLBACK_KEY), keep="first")
    return dup_id, dup_fb
