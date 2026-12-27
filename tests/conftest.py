"""测试辅助：构造最小合法过车记录。"""
import pandas as pd

from cta.schema import RAW_COLUMNS


def row(**kw):
    r = {
        "record_id": "r000000000001",
        "segment_id": "RD-001",
        "detector_id": "DT-0001",
        "vehicle_type": "car",
        "lane_no": "1",
        "event_time": "2026-09-01T00:00:00Z",   # 北京时间 09-01 08:00
        "direction": "inbound",
    }
    r.update(kw)
    return r


def make_df(rows):
    return pd.DataFrame([{c: r[c] for c in RAW_COLUMNS} for r in rows], columns=list(RAW_COLUMNS))
