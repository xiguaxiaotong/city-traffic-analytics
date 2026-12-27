"""字段定义、清洗规则码与统计口径常量。

本模块是全项目“口径”的单一事实来源：生成器、清洗器、SQL 校验、测试与文档
都从这里引用常量，避免多处硬编码导致口径漂移。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------- 原始数据
#: 卡口/检测器过车记录，7 列，全部按字符串读入（避免空字段被推断为 NaN）。
RAW_COLUMNS: tuple[str, ...] = (
    "record_id",
    "segment_id",
    "detector_id",
    "vehicle_type",
    "lane_no",
    "event_time",
    "direction",
)

#: 合法车型白名单（小写），清洗时先 strip + lower 再比对。
VALID_VEHICLE_TYPES: tuple[str, ...] = ("car", "bus", "taxi", "truck", "bike")
#: 合法行驶方向。
VALID_DIRECTIONS: tuple[str, ...] = ("inbound", "outbound")
#: 合法车道号（字符串）。
VALID_LANES: tuple[str, ...] = ("1", "2", "3")

#: 检测器号前缀：仿真/演练检测器产生的流量，整行剔除且不计入任何指标。
SIM_DETECTOR_PREFIX = "sim-"

# ---------------------------------------------------------------- 时区与窗口
#: 统计口径时区固定为北京时间（UTC+8）。北京无夏令时，使用固定偏移，
#: 不依赖操作系统 tzdata，保证跨机器复现结果一致。
BEIJING_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

#: 数据窗口（按北京自然日，左闭右开）：2026-09-01 00:00 至 2026-09-15 00:00。
WINDOW_START_BJ = datetime(2026, 9, 1, 0, 0, 0, tzinfo=BEIJING_TZ)
WINDOW_END_BJ = datetime(2026, 9, 15, 0, 0, 0, tzinfo=BEIJING_TZ)  # 右开
#: 等价 UTC 边界，供解析后直接比较（避免反复做时区换算）。
WINDOW_START_UTC = WINDOW_START_BJ.astimezone(timezone.utc)
WINDOW_END_UTC = WINDOW_END_BJ.astimezone(timezone.utc)

#: 时段粒度：按北京时间整点小时切分，一天 24 个时段（0~23）。
N_HOUR_SLOTS = 24
#: 高峰核对窗口（含端点，北京时间小时）：早高峰 07:00-09:59、晚高峰 17:00-19:59。
MORNING_PEAK = (7, 9)
EVENING_PEAK = (17, 19)

# ---------------------------------------------------------------- 派生列
COL_TIME_UTC = "event_time_utc"
COL_TIME_BJ = "event_time_bj"
COL_DATE = "event_date"
COL_HOUR = "hour_slot"
COL_REASON = "reject_reason"

# ---------------------------------------------------------------- 规则码
#: 清洗规则按下列顺序依次判定，命中即进入隔离区并记录“首个命中”的原因码。
RULE_ORDER: tuple[str, ...] = (
    "R1_BAD_TIME",
    "R2_OUT_OF_WINDOW",
    "R3_BAD_TYPE",
    "R4_NULL_SEGMENT",
    "R5_SIM_DETECTOR",
    "R6_DUP_RECORD_ID",
    "R7_DUP_FALLBACK_KEY",
)

REASON_DESC: dict[str, str] = {
    "R1_BAD_TIME": "过车时间无法按 ISO-8601 解析（空值、非法日期或非时间戳格式）",
    "R2_OUT_OF_WINDOW": "过车时间落在统计窗口 2026-09-01~2026-09-14（北京时间）之外",
    "R3_BAD_TYPE": "vehicle_type / direction / lane_no 归一后不在白名单内",
    "R4_NULL_SEGMENT": "segment_id 为空，无法归属到路段，不参与任何路段级指标",
    "R5_SIM_DETECTOR": "detector_id 以 sim- 开头，判定为仿真检测器/演练流量，整行剔除",
    "R6_DUP_RECORD_ID": "record_id 重复上报，仅保留文件顺序中首次出现的一行",
    "R7_DUP_FALLBACK_KEY": "record_id 为空，按 (segment_id, detector_id, vehicle_type, lane_no, event_time) 五元组判重，仅保留首次",
}

#: 质量报告里按固定顺序输出各原因码计数，便于逐次运行对比。
REASON_ORDER: tuple[str, ...] = RULE_ORDER
