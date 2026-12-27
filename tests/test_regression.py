"""回归测试：黄金快照 + 五个已修复缺陷的回归防线（BUG-001~005 各有一条）。"""
import pandas as pd

from cta.cleaner import clean_events
from cta.dedupe import duplicate_masks
from cta.generator import GenConfig, generate_events
from cta.metrics import hourly_flow, peak_check
from cta.pipeline import compare_flow
from cta.schema import COL_DATE, COL_HOUR, VALID_DIRECTIONS, VALID_VEHICLE_TYPES
from cta.sql_engine import flow_by_segment_hour
from conftest import make_df, row

#: 固定参数小数据集的黄金快照（seed=7, n_segments=6, sims=3）。
#: 一旦清洗规则、生成器或口径被误改，下面三个数会同时变化。
GOLDEN_ROWS_IN = 39227
GOLDEN_CLEAN = 36545
GOLDEN_FLOW = 36545


def _golden():
    df, _ = generate_events(GenConfig(seed=7, n_segments=6, sims=3))
    c = clean_events(df)
    return len(df), len(c.clean), int(hourly_flow(c.clean)["flow"].sum())


def test_BUG001_空record_id不折叠不同路段():
    df = make_df([row(record_id="", segment_id="RD-001"),
                  row(record_id="", segment_id="RD-002"),
                  row(record_id="", segment_id="RD-003")])
    d1, d2 = duplicate_masks(df)
    assert not d1.any() and not d2.any()


def test_BUG002_多轮剔除后掩码不错位():
    rows = [row(record_id=f"r{i}") for i in range(6)]
    rows[1] = row(record_id="r1", event_time="N/A")
    rows[3] = row(record_id="r3", detector_id="sim-x")
    r = clean_events(make_df(rows))
    assert r.stats["rows_clean"] == 4


def test_BUG003_北京时间归日与归时段():
    # 17:30Z = 次日 01:30 北京
    c = clean_events(make_df([row(event_time="2026-09-01T17:30:00Z")])).clean
    assert c.iloc[0][COL_DATE] == "2026-09-02" and c.iloc[0][COL_HOUR] == 1


def test_BUG004_空字段不被当成NULL吞掉():
    r = clean_events(make_df([row(record_id=""), row(record_id=""), row(record_id="r3")]))
    assert r.stats["rows_clean"] == 2
    assert r.stats["by_reason"]["R7_DUP_FALLBACK_KEY"] == 1


def test_BUG005_注入清单与原因码逐项相等():
    df, m = generate_events(GenConfig(seed=23, n_segments=9, sims=6))
    r = clean_events(df)
    assert r.stats["by_reason"]["R5_SIM_DETECTOR"] == m["sim_records"]
    assert all(r.stats["by_reason"][k] == v for k, v in m["injections"].items())


def test_黄金快照_小规模端到端确定性():
    a = _golden()
    b = _golden()
    assert a == b == (GOLDEN_ROWS_IN, GOLDEN_CLEAN, GOLDEN_FLOW)
    assert a[0] > a[1] > 0 and a[2] == a[1]
    # 常量白名单不得被改动
    assert VALID_VEHICLE_TYPES == ("car", "bus", "taxi", "truck", "bike")
    assert VALID_DIRECTIONS == ("inbound", "outbound")


def test_高峰核对_固定输入峰值在晚高峰():
    # 10:00Z = 18:00 北京（晚高峰），00:00Z = 08:00 北京（早高峰）
    c = clean_events(make_df([row(record_id=f"r{i}", event_time="2026-09-01T10:00:00Z") for i in range(5)]
                             + [row(record_id=f"m{i}", event_time="2026-09-01T00:00:00Z") for i in range(2)])).clean
    p = peak_check(c)
    assert p["peak_hour"].iloc[0] == 18 and p["peak_flow"].iloc[0] == 5
    assert bool(p["peak_in_window"].iloc[0]) is True
