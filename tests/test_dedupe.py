"""两级去重判据 D1/D2 的单元测试（BUG-001 的回归防线）。"""
import pandas as pd

from cta.dedupe import FALLBACK_KEY, duplicate_masks
from conftest import make_df, row


def test_回退键是五元组():
    assert FALLBACK_KEY == ("segment_id", "detector_id", "vehicle_type", "lane_no", "event_time")


def test_非空ID重复命中D1():
    df = make_df([row(record_id="a"), row(record_id="a")])
    d1, d2 = duplicate_masks(df)
    assert d1.tolist() == [False, True] and not d2.any()


def test_空ID行不参与D1():
    df = make_df([row(record_id=""), row(record_id=""), row(record_id="")])
    d1, d2 = duplicate_masks(df)
    assert not d1.any()


def test_不同路段空ID不会被合并():
    df = make_df([row(record_id="", segment_id="RD-001"),
                  row(record_id="", segment_id="RD-002"),
                  row(record_id="", segment_id="RD-003")])
    _, d2 = duplicate_masks(df)
    assert not d2.any()


def test_相同五元组空ID命中D2():
    base = dict(record_id="", segment_id="RD-007", detector_id="DT-0010",
                vehicle_type="taxi", lane_no="3", event_time="2026-09-05T08:00:00Z")
    df = make_df([row(**base), row(**base), row(**{**base, "lane_no": "1"})])
    _, d2 = duplicate_masks(df)
    assert d2.tolist() == [False, True, False]


def test_D1与D2互斥():
    df = make_df([row(record_id="a"), row(record_id="a"),
                  row(record_id="", segment_id="RD-009"),
                  row(record_id="", segment_id="RD-009")])
    d1, d2 = duplicate_masks(df)
    assert not (d1 & d2).any()
    assert d1.sum() == 1 and d2.sum() == 1
