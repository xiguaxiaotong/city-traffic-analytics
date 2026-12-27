# 大模型同任务对比实验：统一提示词

> 三个候选（本地 qwen2.5:7b / DeepSeek deepseek-chat / 本项目的内置编码智能体）收到**完全相同**的任务描述与输出格式要求；评测用同一套 13 个用例（`cases.py`），自动执行并逐例判定。

---

你是一名数据开发工程师。请用 Python 3 实现函数：

```python
def flow_by_day_hour(rows: list[dict]) -> dict[str, int]:
    ...
```

输入 `rows` 为城市路网卡口过车记录列表（按到达顺序排列），每行是字符串字段的字典：
`record_id, segment_id, detector_id, vehicle_type, lane_no, event_time, direction`
其中 `event_time` 为 UTC 时间，格式如 `2026-09-01T16:30:00Z`。

按以下顺序判定，命中即丢弃该行：
- R1 `event_time` 无法按 ISO-8601 解析 → 丢弃
- R2 换算为北京时间（UTC+8）后，自然日不在 2026-09-01 ~ 2026-09-14（含两端）→ 丢弃
- R3 `vehicle_type` 去除首尾空白并转小写后不在 `{car, bus, taxi, truck, bike}`，或 `direction` 归一后不在 `{inbound, outbound}`，或 `lane_no` 归一后不在 `{1, 2, 3}` → 丢弃
- R4 `segment_id` 为空 → 丢弃
- R5 `detector_id` 以 `sim-` 开头（忽略大小写）→ 丢弃
- R6 `record_id` 非空且重复出现 → 只保留首次出现的一行
- R7 `record_id` 为空的行，按 `(segment_id, detector_id, vehicle_type, lane_no, event_time)` 五元组判重 → 只保留首次出现的一行（注意归一后的车型/方向/车道不参与该键，用原始字段值）

输出：字典，key 为 `"YYYY-MM-DD|HH"`，其中日期是北京时间的自然日、`HH` 是两位小时（00~23）；value 为该「日期×时段」内有效过车记录的条数（全城汇总，不按路段拆分）。没有记录的时段不要出现在字典里。输入为空时返回 `{}`。

只输出一个 Python 代码块，不要任何解释。
