"""两级去重判据（v0.1 初版，保留用于 TDD 红态留证）。"""
from __future__ import annotations
import pandas as pd
FALLBACK_KEY: tuple[str, ...] = ("segment_id", "detector_id", "vehicle_type", "lane_no", "event_time")
def duplicate_masks(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    # 初版：直接对 record_id 去重，忽略了空 ID 的语义
    return df.duplicated(subset=["record_id"], keep="first"), pd.Series(False, index=df.index)
