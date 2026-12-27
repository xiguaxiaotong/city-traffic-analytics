# -*- coding: utf-8 -*-
"""统一评测用例：覆盖 R1–R7 与时区/窗口边界，期望值均由口径手工推导。"""
from __future__ import annotations


def r(**kw) -> dict:
    base = {
        "record_id": "r0001",
        "segment_id": "RD-001",
        "detector_id": "DT-0001",
        "vehicle_type": "car",
        "lane_no": "1",
        "event_time": "2026-09-02T02:00:00Z",   # 北京 09-02 10:00
        "direction": "inbound",
    }
    base.update(kw)
    return base


CASES: list[dict] = [
    {
        "name": "T1 基础：按日期与整点时段统计流量",
        "rows": [
            r(record_id="r1", segment_id="RD-001"),
            r(record_id="r2", segment_id="RD-002"),
            r(record_id="r3", segment_id="RD-003", event_time="2026-09-02T03:00:00Z"),
        ],
        "expected": {"2026-09-02|10": 2, "2026-09-02|11": 1},
    },
    {
        "name": "T2 相同 record_id 重复上报只算一次",
        "rows": [r(record_id="dup"), r(record_id="dup"), r(record_id="dup")],
        "expected": {"2026-09-02|10": 1},
    },
    {
        "name": "T3 空 record_id 相同五元组折叠为一条",
        "rows": [r(record_id="", lane_no="2"), r(record_id="", lane_no="2")],
        "expected": {"2026-09-02|10": 1},
    },
    {
        "name": "T4 UTC 16:30 属于北京次日 00 时段（时区归日）",
        "rows": [r(record_id="r1", event_time="2026-09-01T16:30:00Z")],
        "expected": {"2026-09-02|00": 1},
    },
    {
        "name": "T5 窗口右界：09-14 23:59 保留，09-15 00:00 丢弃",
        "rows": [
            r(record_id="r1", event_time="2026-09-14T15:59:00Z"),
            r(record_id="r2", event_time="2026-09-14T16:00:00Z"),
        ],
        "expected": {"2026-09-14|23": 1},
    },
    {
        "name": "T6 窗口左界：09-01 00:30 保留，08-31 23:30 丢弃",
        "rows": [
            r(record_id="r1", event_time="2026-08-31T16:30:00Z"),
            r(record_id="r2", event_time="2026-08-31T15:30:00Z"),
        ],
        "expected": {"2026-09-01|00": 1},
    },
    {
        "name": "T7 非法时间（空/N/A/非法日期）全部丢弃",
        "rows": [
            r(record_id="r1", event_time=""),
            r(record_id="r2", event_time="N/A"),
            r(record_id="r3", event_time="2026-13-45T25:61:00Z"),
        ],
        "expected": {},
    },
    {
        "name": "T8 车型 strip+lower 归一，白名单外丢弃",
        "rows": [
            r(record_id="r1", vehicle_type="  CAR "),
            r(record_id="r2", direction="INBOUND", lane_no=" 2 "),
            r(record_id="r3", vehicle_type="van"),
            r(record_id="r4", direction="north"),
        ],
        "expected": {"2026-09-02|10": 2},
    },
    {
        "name": "T9 空 segment_id 丢弃",
        "rows": [r(record_id="r1", segment_id=""), r(record_id="r2")],
        "expected": {"2026-09-02|10": 1},
    },
    {
        "name": "T10 仿真检测器（忽略大小写）丢弃",
        "rows": [
            r(record_id="r1", detector_id="sim-0001dead"),
            r(record_id="r2", detector_id="SIM-0002beef"),
            r(record_id="r3", detector_id="DT-0003"),
        ],
        "expected": {"2026-09-02|10": 1},
    },
    {
        "name": "T11 不同路段的空 record_id 行不得互相合并",
        "rows": [
            r(record_id="", segment_id="RD-001"),
            r(record_id="", segment_id="RD-002"),
            r(record_id="", segment_id="RD-003"),
        ],
        "expected": {"2026-09-02|10": 3},
    },
    {
        "name": "T12 空输入返回空字典",
        "rows": [],
        "expected": {},
    },
    {
        "name": "T13 综合：七条规则同时命中",
        "rows": [
            # 09-02 09 时段保留 1 条（同 record_id 折叠）
            r(record_id="a1", event_time="2026-09-02T01:00:00Z"),
            r(record_id="a1", event_time="2026-09-02T01:00:00Z"),
            # 09-02 13 时段保留 1 条（空 ID 五元组折叠）
            r(record_id="", segment_id="RD-002", detector_id="DT-0004", vehicle_type="bus",
              lane_no="2", event_time="2026-09-02T05:00:00Z"),
            r(record_id="", segment_id="RD-002", detector_id="DT-0004", vehicle_type="bus",
              lane_no="2", event_time="2026-09-02T05:00:00Z"),
            # 丢弃：仿真检测器
            r(record_id="b1", detector_id="sim-9", event_time="2026-09-02T03:00:00Z"),
            # 丢弃：空路段
            r(record_id="c1", segment_id="", event_time="2026-09-02T03:00:00Z"),
            # 09-03 00 时段保留：UTC 16:10 -> 北京 09-03 00:10，车型大写归一
            r(record_id="d1", vehicle_type=" BUS ", event_time="2026-09-02T16:10:00Z"),
            # 丢弃：窗口外
            r(record_id="f1", event_time="2026-09-15T01:00:00Z"),
            # 丢弃：时间非法
            r(record_id="g1", event_time="bad"),
            # 丢弃：车型非法
            r(record_id="h1", vehicle_type="van", event_time="2026-09-02T04:00:00Z"),
        ],
        "expected": {"2026-09-02|09": 1, "2026-09-02|13": 1, "2026-09-03|00": 1},
    },
]
