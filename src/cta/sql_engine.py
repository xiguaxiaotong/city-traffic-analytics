"""DuckDB SQL 独立实现（用于交叉校验 pandas 流水线）。

为什么要有两份实现？
    pandas 代码写错时，单测只能验证“我们以为的口径”；用 SQL 把同一套规则
    独立再写一遍、按「日期 × 时段 × 路段」逐行比对流量，能抓出时区、
    去重顺序这类实现级偏差，也是“核对高峰值”的第二条独立证据。
"""
from __future__ import annotations

import duckdb
import pandas as pd

from .schema import (
    SIM_DETECTOR_PREFIX,
    VALID_DIRECTIONS,
    VALID_LANES,
    VALID_VEHICLE_TYPES,
    WINDOW_END_UTC,
    WINDOW_START_UTC,
)

_SQL = """
WITH raw AS (
    SELECT row_number() OVER () AS rn, * FROM read_csv('{path}', header = true, all_varchar = true)
),
parsed AS (
    -- 注意：read_csv 默认把空字段读成 NULL，必须先 coalesce 成空串，
    -- 否则 record_id 为空的行会在 record_id = '' 判断处被 NULL 吞掉（BUG-004）
    SELECT rn,
           coalesce(trim(record_id), '')               AS record_id,
           coalesce(trim(segment_id), '')                AS segment_id,
           coalesce(trim(detector_id), '')               AS detector_id,
           coalesce(lower(trim(vehicle_type)), '')       AS vehicle_type,
           coalesce(trim(lane_no), '')                   AS lane_no,
           coalesce(lower(trim(direction)), '')          AS direction,
           try_cast(trim(event_time) AS TIMESTAMPTZ)      AS ts
    FROM raw
),
valid AS (
    SELECT * FROM parsed
    WHERE ts IS NOT NULL
      AND ts >= TIMESTAMPTZ '{w_start}'
      AND ts <  TIMESTAMPTZ '{w_end}'
      AND vehicle_type IN {types}
      AND direction IN {dirs}
      AND lane_no IN {lanes}
      AND segment_id <> ''
      AND NOT (lower(detector_id) LIKE '{sim}%')
),
ranked AS (
    SELECT *,
           CASE WHEN record_id <> '' THEN row_number() OVER (PARTITION BY record_id ORDER BY rn) END AS r_id,
           CASE WHEN record_id =  '' THEN row_number() OVER (
               PARTITION BY segment_id, detector_id, vehicle_type, lane_no, ts ORDER BY rn) END AS r_fb
    FROM valid
),
kept AS (
    SELECT * FROM ranked WHERE (record_id <> '' AND r_id = 1) OR (record_id = '' AND r_fb = 1)
)
-- 归日与归时段：先把 TIMESTAMPTZ 换成 UTC 墙钟时间，再 +8 小时得到北京时间。
-- 不能直接 CAST(ts AS DATE)：那会按 UTC 归日，北京时间 00:00–08:00 的过车会算到前一天。
SELECT CAST(bj AS DATE)                    AS event_date,
       CAST(EXTRACT(hour FROM bj) AS BIGINT) AS hour_slot,
       segment_id,
       COUNT(*)                            AS flow
FROM (SELECT (ts AT TIME ZONE 'UTC') + INTERVAL 8 HOUR AS bj, segment_id FROM kept)
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
"""


def flow_by_segment_hour(raw_csv: str) -> pd.DataFrame:
    """读取原始 CSV，用一条 SQL 完成清洗、去重、按日期×时段×路段聚合。"""
    sql = _SQL.format(
        path=str(raw_csv).replace("'", "''"),
        w_start=WINDOW_START_UTC.strftime("%Y-%m-%d %H:%M:%S+00"),
        w_end=WINDOW_END_UTC.strftime("%Y-%m-%d %H:%M:%S+00"),
        types="(" + ", ".join(f"'{t}'" for t in VALID_VEHICLE_TYPES) + ")",
        dirs="(" + ", ".join(f"'{d}'" for d in VALID_DIRECTIONS) + ")",
        lanes="(" + ", ".join(f"'{l}'" for l in VALID_LANES) + ")",
        sim=SIM_DETECTOR_PREFIX,
    )
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    df = con.execute(sql).df()
    con.close()
    df["event_date"] = pd.to_datetime(df["event_date"]).dt.strftime("%Y-%m-%d")
    df["hour_slot"] = df["hour_slot"].astype("int64")
    return df[["event_date", "hour_slot", "segment_id", "flow"]]
