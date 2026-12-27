"""生成器的确定性、窗口约束与注入清单对账。"""
import hashlib
import json
from pathlib import Path

import pandas as pd

from cta.cleaner import clean_events
from cta.generator import GenConfig, generate_events, write_dataset
from cta.schema import RAW_COLUMNS, WINDOW_END_UTC, WINDOW_START_UTC


def test_同seed生成逐字节一致():
    a, _ = generate_events(GenConfig(seed=7, n_segments=6, sims=4))
    b, _ = generate_events(GenConfig(seed=7, n_segments=6, sims=4))
    assert a.equals(b)


def test_不同seed结果不同():
    a, _ = generate_events(GenConfig(seed=7, n_segments=6, sims=4))
    b, _ = generate_events(GenConfig(seed=8, n_segments=6, sims=4))
    assert not a.equals(b)


def test_列顺序与字段数():
    a, _ = generate_events(GenConfig(seed=3, n_segments=5, sims=2))
    assert tuple(a.columns) == RAW_COLUMNS
    assert len(a) > 0


def test_注入清单计数与清洗原因码逐项相等():
    a, m = generate_events(GenConfig(seed=11, n_segments=8, sims=5))
    r = clean_events(a)
    for code, n in m["injections"].items():
        assert r.stats["by_reason"][code] == n, code
    assert r.stats["by_reason"]["R5_SIM_DETECTOR"] == m["sim_records"]


def test_基础记录都在北京窗口内():
    a, m = generate_events(GenConfig(seed=5, n_segments=6, sims=3))
    sim = a["detector_id"].str.startswith("sim-")
    ts = pd.to_datetime(a.loc[~sim, "event_time"], format="ISO8601", utc=True, errors="coerce")
    good = ts.dropna()
    outside = int(((good < WINDOW_START_UTC) | (good >= WINDOW_END_UTC)).sum())
    # 窗口外的行只应来自 R2 的受控注入（其数量写进 manifest）
    assert outside == m["injections"]["R2_OUT_OF_WINDOW"]


def test_落盘写入sha256与清单(tmp_path: Path):
    m = write_dataset(tmp_path, GenConfig(seed=9, n_segments=5, sims=2))
    csv = tmp_path / "events.csv"
    assert hashlib.sha256(csv.read_bytes()).hexdigest() == m["sha256"]
    saved = json.loads((tmp_path / "injection_manifest.json").read_text(encoding="utf-8"))
    assert saved["total_rows"] == m["total_rows"]
    assert saved["config"]["seed"] == 9
