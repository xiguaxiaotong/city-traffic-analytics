# city-traffic-analytics

> 大数据综合实训 · 选题 01 · 江西水利电力大学 信息工程学院

基于大数据的城市交通网系统：**按路段和时段统计流量，核对高峰值**。
全部数据为合成过车记录，不含真实车牌与个人轨迹；pandas 为主链路，
DuckDB SQL 为独立第二实现，逐「日期 × 时段 × 路段」交叉校验。

## 快速开始

```bash
pip install -e .            # 提供 cta 命令
cta gen --out data/raw      # 生成合成过车记录（271,273 行，sha256 可校验）
cta run --input data/raw/events.csv --outdir outputs
cta verify --input data/raw/events.csv --outdir outputs
pytest -q
python scripts/bench.py
python scripts/drill_independent_peak.py --date 2026-09-10
python experiments/llm_compare/run_experiment.py
```

## 目录

| 路径 | 内容 |
|---|---|
| `src/cta/schema.py` | 口径单一事实来源：字段、白名单、时区、窗口、R1–R7 规则码 |
| `src/cta/generator.py` | 合成数据生成器（双峰时段权重、路段权重、受控脏数据注入清单） |
| `src/cta/cleaner.py`, `dedupe.py` | R1–R7 短路清洗、隔离区、两级去重 D1/D2 |
| `src/cta/metrics.py` | 日期×时段×路段流量、逐日高峰核对、路段排名、车型构成 |
| `src/cta/sql_engine.py` | DuckDB 独立实现（一条 SQL，五个 CTE） |
| `src/cta/pipeline.py`, `cli.py`, `dashboard.py` | 编排、命令行、离线 HTML 看板 |
| `tests/` | 51 例单元 / 异常 / 回归 / SQL 一致性测试 |
| `docs/00-需求规格.md`, `docs/design/` | 需求规格、总体设计、详细设计、架构图 |
| `docs/process/` | AI 决策记录、选型对比、人机分工、里程碑、测试记录、代码审查、交付与复现、证据索引 |
| `docs/evidence/` | 红态留档、最终测试结果、性能对照、复现演练、结果快照、任务看板 |

## 关键实测（seed=20261012）

- 输入 271,273 行 / 16.8 MB，sha256 `4375ce5d…f014a3b7b`；有效 243,948 行（89.93%），隔离 27,325 行
- 11,877 组「日期×时段×路段」流量，pandas 与 SQL 逐行一致
- 14/14 天的全城峰值小时均为 18:00，落在晚高峰 17–19 点窗口内；峰值流量 1,403 ~ 2,065
- 51 例测试全部通过；端到端约 12 s
