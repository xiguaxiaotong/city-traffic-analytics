# 大模型同任务对比实验结果

生成时间：2026-12-27T03:32:02+00:00 ｜ 统一用例：13 个（`cases.py`）

| 候选 | 厂商 | 协作方式 | 单次耗时 | tokens(入/出) | 可执行 | 通过用例 | 失败用例 |
|---|---|---|---|---|---|---|---|
| qwen2.5:7b | 阿里通义（本地 Ollama） | 单轮直出 | 18.45s | 534/540 | 是 | 2/13 | T1, T2, T3, T4, T5, T6, T8, T9, T10, T11, T13 |
| deepseek-chat | DeepSeek | 单轮直出 | 2.59s | 495/683 | 是 | 13/13 | — |
| WorkBuddy 内置模型（多轮+工具） | 腾讯 WorkBuddy | 多轮对话 + 读写文件/跑测试等工具调用 + 人工审查 | 多轮协作，不计单次 | — | 是 | 13/13 | — |

## qwen2.5:7b 失败明细
- **T1 基础：按日期与整点时段统计流量**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T2 相同 record_id 重复上报只算一次**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T3 空 record_id 相同五元组折叠为一条**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T4 UTC 16:30 属于北京次日 00 时段（时区归日）**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T5 窗口右界：09-14 23:59 保留，09-15 00:00 丢弃**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T6 窗口左界：09-01 00:30 保留，08-31 23:30 丢弃**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T8 车型 strip+lower 归一，白名单外丢弃**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T9 空 segment_id 丢弃**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T10 仿真检测器（忽略大小写）丢弃**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T11 不同路段的空 record_id 行不得互相合并**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
- **T13 综合：七条规则同时命中**：TypeError: tzinfo argument must be None or of a tzinfo subclass, not type 'str'
