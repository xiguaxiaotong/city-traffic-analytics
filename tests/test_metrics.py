"""指标口径的单元测试：时段归属、流量聚合、高峰核对。"""
import pandas as pd

from cta.metrics import daily_flow, hourly_flow, peak_check, segment_ranking, vehicle_mix
from cta.schema import EVENING_PEAK, MORNING_PEAK
from conftest import make_df, row


def _clean_df(rows):
    """复用清洗器产生带派生列的表。"""
    from cta.cleaner import clean_events
    return clean_events(make_df(rows)).clean


def test_北京时间08点归属时段8():
    c = _clean_df([row()])
    assert c.iloc[0]["event_date"] == "2026-09-01"
    assert c.iloc[0]["hour_slot"] == 8


def test_UTC跨日按北京时间归日():
    # 16:30Z = 次日 00:30 北京，应归到 09-02 的 0 时段
    c = _clean_df([row(event_time="2026-09-01T16:30:00Z")])
    assert c.iloc[0]["event_date"] == "2026-09-02" and c.iloc[0]["hour_slot"] == 0


def test_按路段与时段统计流量():
    rows = [row(record_id="a", segment_id="RD-001", event_time="2026-09-01T00:10:00Z"),
            row(record_id="b", segment_id="RD-001", event_time="2026-09-01T00:50:00Z"),
            row(record_id="c", segment_id="RD-002", event_time="2026-09-01T01:10:00Z")]
    h = hourly_flow(_clean_df(rows))
    assert len(h) == 2
    assert h[h["segment_id"] == "RD-001"]["flow"].iloc[0] == 2
    assert h["hour_slot"].tolist() == [8, 9]


def test_方向与重载车拆分计数():
    rows = [row(record_id="a", direction="inbound", vehicle_type="bus"),
            row(record_id="b", direction="outbound", vehicle_type="car")]
    h = hourly_flow(_clean_df(rows))
    assert h["inbound"].iloc[0] == 1 and h["outbound"].iloc[0] == 1
    assert h["heavy"].iloc[0] == 1


def test_高峰核对窗口常量与峰值判定():
    assert MORNING_PEAK == (7, 9) and EVENING_PEAK == (17, 19)
    rows = [row(record_id=f"r{i}", event_time=f"2026-09-01T{10 + i // 20:02d}:00:00Z") for i in range(3)]
    # 10Z = 18 点北京，属于晚高峰窗口
    p = peak_check(_clean_df(rows))
    assert p["peak_hour"].iloc[0] == 18
    assert bool(p["peak_in_window"].iloc[0]) is True
    assert p["peak_flow"].iloc[0] == 3


def test_路段排名与车型构成():
    rows = [row(record_id="a", segment_id="RD-001", vehicle_type="truck"),
            row(record_id="b", segment_id="RD-001", vehicle_type="car"),
            row(record_id="c", segment_id="RD-002", vehicle_type="car")]
    s = segment_ranking(_clean_df(rows))
    m = vehicle_mix(_clean_df(rows))
    assert s.iloc[0]["segment_id"] == "RD-001" and s.iloc[0]["total_flow"] == 2
    assert abs(m["ratio"].sum() - 1.0) < 1e-6
    assert m.iloc[0]["vehicle_type"] == "car"


def test_按日汇总的峰值小时():
    rows = [row(record_id="a", event_time="2026-09-01T00:00:00Z"),
            row(record_id="b", event_time="2026-09-01T10:00:00Z"),
            row(record_id="c", event_time="2026-09-01T10:30:00Z")]
    d = daily_flow(_clean_df(rows))
    assert d["flow"].iloc[0] == 3
    assert d["peak_hour"].iloc[0] == 18 and d["peak_flow"].iloc[0] == 2
