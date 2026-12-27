"""指标计算：按路段和时段统计流量，并核对高峰值。

所有指标只基于清洗后的干净表，时间列已经物化为北京时间自然日与整点时段，
本模块不再做任何时区换算，避免口径漂移。
"""
from __future__ import annotations

import pandas as pd

from .schema import COL_DATE, COL_HOUR, EVENING_PEAK, MORNING_PEAK

HOURLY_COLUMNS = ["event_date", "hour_slot", "segment_id", "flow",
                  "inbound", "outbound", "heavy"]
DAILY_COLUMNS = ["event_date", "flow", "segments_active", "peak_hour", "peak_flow"]
PEAK_COLUMNS = ["event_date", "peak_hour", "peak_flow", "morning_flow", "evening_flow",
               "peak_in_window", "second_hour", "second_flow"]
SEGMENT_COLUMNS = ["segment_id", "total_flow", "daily_avg", "peak_hour", "peak_flow", "heavy_ratio"]
MIX_COLUMNS = ["vehicle_type", "flow", "ratio"]


def _empty(cols: list[str]) -> pd.DataFrame:
    return pd.DataFrame(columns=cols)


def hourly_flow(df: pd.DataFrame) -> pd.DataFrame:
    """核心指标：event_date × hour_slot × segment_id 三维流量表。"""
    if df.empty:
        return _empty(HOURLY_COLUMNS)
    g = df.groupby([COL_DATE, COL_HOUR, "segment_id"], observed=True)
    out = g.agg(
        flow=("record_id", "size"),
        inbound=("direction", lambda s: int((s == "inbound").sum())),
        outbound=("direction", lambda s: int((s == "outbound").sum())),
        heavy=("vehicle_type", lambda s: int(s.isin(["bus", "truck"]).sum())),
    ).reset_index()
    return out[HOURLY_COLUMNS].sort_values([COL_DATE, COL_HOUR, "segment_id"]).reset_index(drop=True)


def daily_flow(df: pd.DataFrame) -> pd.DataFrame:
    """按日汇总全城流量、活跃路段数与当日全城峰值小时。"""
    if df.empty:
        return _empty(DAILY_COLUMNS)
    city_hour = df.groupby([COL_DATE, COL_HOUR], observed=True).size().rename("flow").reset_index()
    idx = city_hour.groupby(COL_DATE)["flow"].idxmax()
    peaks = city_hour.loc[idx, [COL_DATE, COL_HOUR, "flow"]].rename(
        columns={COL_HOUR: "peak_hour", "flow": "peak_flow"})
    total = df.groupby(COL_DATE, observed=True).agg(
        flow=("record_id", "size"), segments_active=("segment_id", "nunique")).reset_index()
    return total.merge(peaks, on=COL_DATE, how="left")[DAILY_COLUMNS]


def peak_check(df: pd.DataFrame) -> pd.DataFrame:
    """核对高峰值：逐日取全城小时流量峰值，检查是否落在早晚高峰窗口内。

    同时给出早/晚高峰窗口合计流量与第二高峰小时，供人工复核“峰值不是偶发噪声”。
    """
    if df.empty:
        return _empty(PEAK_COLUMNS)
    ch = df.groupby([COL_DATE, COL_HOUR], observed=True).size().rename("flow").reset_index()
    rows: list[dict] = []
    for d, sub in ch.groupby(COL_DATE, observed=True):
        sub = sub.sort_values("flow", ascending=False)
        top = sub.iloc[0]
        second = sub.iloc[min(1, len(sub) - 1)]
        h = int(top[COL_HOUR])
        in_window = (MORNING_PEAK[0] <= h <= MORNING_PEAK[1]) or (EVENING_PEAK[0] <= h <= EVENING_PEAK[1])
        morning = int(sub[sub[COL_HOUR].between(*MORNING_PEAK)]["flow"].sum())
        evening = int(sub[sub[COL_HOUR].between(*EVENING_PEAK)]["flow"].sum())
        rows.append({
            "event_date": d, "peak_hour": h, "peak_flow": int(top["flow"]),
            "morning_flow": morning, "evening_flow": evening,
            "peak_in_window": bool(in_window),
            "second_hour": int(second[COL_HOUR]), "second_flow": int(second["flow"]),
        })
    return pd.DataFrame(rows)[PEAK_COLUMNS]


def segment_ranking(df: pd.DataFrame) -> pd.DataFrame:
    """路段流量排名：总流量、日均、峰值小时与峰值流量、重载车占比。"""
    if df.empty:
        return _empty(SEGMENT_COLUMNS)
    n_days = max(df[COL_DATE].nunique(), 1)
    sh = df.groupby(["segment_id", COL_HOUR], observed=True).size().rename("flow").reset_index()
    idx = sh.groupby("segment_id")["flow"].idxmax()
    peaks = sh.loc[idx, ["segment_id", COL_HOUR, "flow"]].rename(
        columns={COL_HOUR: "peak_hour", "flow": "peak_flow"}).set_index("segment_id")
    g = df.groupby("segment_id", observed=True).agg(
        total_flow=("record_id", "size"),
        heavy=("vehicle_type", lambda s: int(s.isin(["bus", "truck"]).sum())),
    )
    g["daily_avg"] = (g["total_flow"] / n_days).round(1)
    g["heavy_ratio"] = (g["heavy"] / g["total_flow"]).round(4)
    out = g.reset_index()[["segment_id", "total_flow", "daily_avg", "heavy_ratio"]].merge(
        peaks.reset_index(), on="segment_id", how="left")
    return out[SEGMENT_COLUMNS].sort_values("total_flow", ascending=False).reset_index(drop=True)


def vehicle_mix(df: pd.DataFrame) -> pd.DataFrame:
    """车型构成（用于解释高峰值里重载车的占比）。"""
    if df.empty:
        return _empty(MIX_COLUMNS)
    out = df.groupby("vehicle_type", observed=True).size().rename("flow").reset_index()
    out["ratio"] = (out["flow"] / len(df)).round(4)
    return out[MIX_COLUMNS].sort_values("flow", ascending=False).reset_index(drop=True)
