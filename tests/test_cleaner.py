"""清洗规则 R1~R7 的单元测试。"""
import pandas as pd
import pytest

from cta.cleaner import clean_events
from cta.schema import COL_DATE, COL_HOUR, COL_REASON
from conftest import make_df, row


def test_合法记录全部保留():
    r = clean_events(make_df([row()]))
    assert r.stats["rows_clean"] == 1 and r.stats["rows_quarantined"] == 0


def test_R1_坏时间进隔离区():
    r = clean_events(make_df([row(), row(event_time="N/A", record_id="r2")]))
    assert r.stats["by_reason"]["R1_BAD_TIME"] == 1
    assert r.quarantine.iloc[0][COL_REASON] == "R1_BAD_TIME"


def test_R2_窗口外时间进隔离区():
    r = clean_events(make_df([row(), row(event_time="2026-09-14T16:00:01Z", record_id="r2")]))
    assert r.stats["by_reason"]["R2_OUT_OF_WINDOW"] == 1


def test_R2_右开边界_窗口结束时刻被排除():
    r = clean_events(make_df([row(event_time="2026-09-14T15:59:59Z"),
                              row(event_time="2026-09-14T16:00:00Z", record_id="r2")]))
    assert r.stats["rows_clean"] == 1
    assert r.stats["by_reason"]["R2_OUT_OF_WINDOW"] == 1


def test_R3_非法车型_方向_车道():
    r = clean_events(make_df([row(), row(record_id="r2", vehicle_type="van"),
                              row(record_id="r3", direction="north"),
                              row(record_id="r4", lane_no="9")]))
    assert r.stats["by_reason"]["R3_BAD_TYPE"] == 3


def test_R3_大小写与空格归一化后合法():
    r = clean_events(make_df([row(record_id="r1", vehicle_type="  CAR ", direction="INBOUND", lane_no=" 2 ")]))
    assert r.stats["rows_clean"] == 1


def test_R4_空路段编号进隔离区():
    r = clean_events(make_df([row(), row(record_id="r2", segment_id="  ")]))
    assert r.stats["by_reason"]["R4_NULL_SEGMENT"] == 1


def test_R5_仿真检测器整行剔除():
    r = clean_events(make_df([row(), row(record_id="r2", detector_id="sim-0001dead")]))
    assert r.stats["by_reason"]["R5_SIM_DETECTOR"] == 1


def test_R6_重复record_id只保留首条():
    r = clean_events(make_df([row(record_id="r1", lane_no="1"), row(record_id="r1", lane_no="2")]))
    assert r.stats["by_reason"]["R6_DUP_RECORD_ID"] == 1
    assert r.clean.iloc[0]["lane_no"] == "1"


def test_R7_空record_id按五元组判重():
    base = dict(record_id="", segment_id="RD-002", detector_id="DT-0004",
                vehicle_type="bus", lane_no="2", event_time="2026-09-03T04:00:00Z")
    r = clean_events(make_df([row(**base), row(**base),
                              row(**{**base, "lane_no": "3"}),
                              row(**{**base, "segment_id": "RD-003"})]))
    assert r.stats["by_reason"]["R7_DUP_FALLBACK_KEY"] == 1
    assert r.stats["rows_clean"] == 3


def test_规则短路_首个命中才算原因():
    # 同时坏时间 + 非法车型 + 仿真检测器，应只记 R1
    r = clean_events(make_df([row(event_time="N/A", vehicle_type="van", detector_id="sim-x")]))
    assert r.stats["by_reason"]["R1_BAD_TIME"] == 1
    assert r.stats["by_reason"]["R3_BAD_TYPE"] == 0
    assert r.stats["by_reason"]["R5_SIM_DETECTOR"] == 0


def test_行数守恒与派生列():
    r = clean_events(make_df([row(), row(record_id="r2", event_time="bad"),
                              row(record_id="r3", detector_id="sim-x")]))
    assert r.stats["rows_in"] == r.stats["rows_clean"] + r.stats["rows_quarantined"]
    assert set(r.clean[COL_DATE]) == {"2026-09-01"}
    assert set(r.clean[COL_HOUR]) == {8}
    assert COL_REASON in r.quarantine.columns
