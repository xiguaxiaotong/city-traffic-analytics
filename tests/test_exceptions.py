"""异常与边界：缺列、空输入、全脏数据、空指标表。"""
import pandas as pd
import pytest

from cta.cleaner import EmptyInputError, SchemaError, clean_events
from cta.metrics import daily_flow, hourly_flow, peak_check, segment_ranking, vehicle_mix
from cta.pipeline import load_raw
from conftest import make_df, row


def test_缺少必需列抛SchemaError():
    with pytest.raises(SchemaError):
        clean_events(pd.DataFrame({"record_id": ["a"]}))


def test_空DataFrame不崩溃():
    r = clean_events(make_df([]))
    assert r.stats["rows_in"] == 0 and r.stats["rows_clean"] == 0


def test_空文件抛EmptyInputError(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(EmptyInputError):
        load_raw(p)


def test_只有表头抛EmptyInputError(tmp_path):
    p = tmp_path / "header.csv"
    p.write_text("record_id,segment_id\n", encoding="utf-8")
    with pytest.raises(EmptyInputError):
        load_raw(p)


def test_全部记录被隔离时指标表带列但不报错():
    r = clean_events(make_df([row(event_time="N/A")]))
    assert r.stats["rows_clean"] == 0
    for f in (hourly_flow, daily_flow, peak_check, segment_ranking, vehicle_mix):
        out = f(r.clean)
        assert isinstance(out, pd.DataFrame) and len(out) == 0 and len(out.columns) > 0


def test_空输入的守恒断言成立():
    r = clean_events(make_df([]))
    assert r.stats["rows_in"] == r.stats["rows_clean"] + r.stats["rows_quarantined"]


def test_空隔离区也带原因码列():
    r = clean_events(make_df([row()]))
    assert "reject_reason" in r.quarantine.columns and len(r.quarantine) == 0


def test_大写仿真前缀仍能识别():
    r = clean_events(make_df([row(detector_id="SIM-0001DEAD")]))
    assert r.stats["by_reason"]["R5_SIM_DETECTOR"] == 1


def test_时间格式带时区偏移可解析():
    r = clean_events(make_df([row(event_time="2026-09-01T08:00:00+08:00")]))
    assert r.stats["rows_clean"] == 1


def test_多轮剔除后索引不错位():
    rows = [row(record_id=f"r{i}") for i in range(5)]
    rows[0] = row(record_id="r0", event_time="N/A")
    rows[1] = row(record_id="r1", detector_id="sim-x")
    rows[2] = row(record_id="r2", vehicle_type="van")
    rows[3] = row(record_id="r3", segment_id="")
    r = clean_events(make_df(rows))
    assert r.stats["rows_clean"] == 1
    assert r.clean.iloc[0]["record_id"] == "r4"
