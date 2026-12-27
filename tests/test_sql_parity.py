"""SQL 独立实现与 pandas 主链路的交叉校验单元测试。"""
import pandas as pd

from cta.cleaner import clean_events
from cta.generator import GenConfig, generate_events
from cta.metrics import hourly_flow
from cta.pipeline import compare_flow
from cta.sql_engine import flow_by_segment_hour


def _write_csv(tmp_path, cfg):
    df, _ = generate_events(cfg)
    p = tmp_path / "events.csv"
    df.to_csv(p, index=False, encoding="utf-8", lineterminator="\n")
    return df, p


def test_两套实现逐组一致(tmp_path):
    df, p = _write_csv(tmp_path, GenConfig(seed=31, n_segments=6, sims=4))
    pd_h = hourly_flow(clean_events(df).clean)
    sql_h = flow_by_segment_hour(str(p))
    r = compare_flow(pd_h, sql_h)
    assert r["matched"] is True and r["groups"] == len(pd_h)
    assert r["mismatches"] == []


def test_SQL归日不越出14天窗口(tmp_path):
    _, p = _write_csv(tmp_path, GenConfig(seed=41, n_segments=5, sims=3))
    sql_h = flow_by_segment_hour(str(p))
    assert set(sql_h["event_date"]) <= {f"2026-09-{d:02d}" for d in range(1, 15)}
    assert sql_h["hour_slot"].between(0, 23).all()


def test_compare_flow能发现人为差异():
    a = pd.DataFrame({"event_date": ["2026-09-01"], "hour_slot": [8],
                      "segment_id": ["RD-001"], "flow": [10]})
    b = pd.DataFrame({"event_date": ["2026-09-01"], "hour_slot": [8],
                      "segment_id": ["RD-001"], "flow": [11]})
    r = compare_flow(a, b)
    assert r["matched"] is False and len(r["mismatches"]) == 1
