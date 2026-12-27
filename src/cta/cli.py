"""命令行入口：gen / run / verify 三个子命令。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .generator import GenConfig, write_dataset
from .pipeline import run_pipeline, sha256_of
from .schema import REASON_DESC, REASON_ORDER


def _print_run_report(result) -> None:
    s, m, t = result.stats, result.meta, result.timings
    print(f"[1/4] 加载原始过车记录        {s['rows_in']:>9,} 行  ({t['load']:.2f}s)")
    print(f"[2/4] 清洗与隔离              {s['rows_clean']:>9,} 行有效 / {s['rows_quarantined']:,} 行隔离  ({t['clean']:.2f}s)")
    print("      规则顺序: " + " -> ".join(s["rule_order"]))
    print("      原因码                 行数   说明")
    for code in REASON_ORDER:
        print(f"      {code:<22}{s['by_reason'][code]:>8,}   {REASON_DESC[code]}")
    hourly = None
    if "flow_hourly" in result.outputs:
        import pandas as pd
        hourly = pd.read_csv(result.outputs["flow_hourly"])
    print(f"[3/4] 指标计算                {len(hourly) if hourly is not None else 0:,} 组「日期×时段×路段」流量  ({t['metrics']:.2f}s)")
    if result.parity.get("checked"):
        ok = "✓ 逐行一致" if result.parity["matched"] else "✗ 存在差异"
        print(f"      SQL 交叉校验            {result.parity['groups']:,} 组  {ok}  ({t['sql']:.2f}s)")
        for bad in result.parity["mismatches"]:
            print(f"      差异: {bad}")
    print(f"      有效率 {s['valid_ratio'] * 100:.2f}%  |  重复率 {s['duplicate_ratio'] * 100:.2f}%")
    print(f"[4/4] 结果与看板落盘          {m['input'][:0]}{', '.join(p.name for p in list(result.outputs.values())[:7])}")
    if "dashboard" in t:
        print(f"      看板生成 {t['dashboard']:.2f}s")
    print(f"合计 {t['total']:.2f}s  |  输入 sha256 {m['input_sha256']}")
    if "peak_check" in result.outputs:
        import pandas as pd
        pk = pd.read_csv(result.outputs["peak_check"])
        n = int(pk["peak_in_window"].sum())
        print(f"高峰核对: {n}/{len(pk)} 天的峰值小时落在早高峰 07-09 或晚高峰 17-19 窗口内")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cta", description="基于大数据的城市交通网系统（实训选题 01）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gen", help="生成合成过车记录数据集")
    g.add_argument("--out", default="data/raw")
    g.add_argument("--seed", type=int, default=20261012)
    g.add_argument("--segments", type=int, default=40)
    g.add_argument("--sims", type=int, default=60)

    r = sub.add_parser("run", help="清洗、统计流量并交叉校验")
    r.add_argument("--input", default="data/raw/events.csv")
    r.add_argument("--outdir", default="outputs")
    r.add_argument("--no-sql", action="store_true")
    r.add_argument("--no-dashboard", action="store_true")

    v = sub.add_parser("verify", help="核对输入文件与上次运行结果")
    v.add_argument("--input", default="data/raw/events.csv")
    v.add_argument("--outdir", default="outputs")

    a = ap.parse_args(argv)
    if a.cmd == "gen":
        cfg = GenConfig(seed=a.seed, n_segments=a.segments, sims=a.sims)
        m = write_dataset(Path(a.out), cfg)
        print(f"已生成 {a.out}/events.csv")
        print(f"  seed        {m['seed']}")
        print(f"  总行数      {m['total_rows']:,}  ({m['file_bytes'] / 1024 / 1024:.1f} MB)")
        print(f"  基础记录    {m['base_records']:,}  |  仿真检测器 {m['sim_records']:,}")
        print("  注入清单    " + "  ".join(f"{k}={v:,}" for k, v in m["injections"].items()))
        print(f"  sha256      {m['sha256']}")
        return 0
    if a.cmd == "run":
        result = run_pipeline(a.input, a.outdir,
                              sql_check=not a.no_sql,
                              with_dashboard=not a.no_dashboard)
        _print_run_report(result)
        return 0 if (not result.parity.get("checked") or result.parity["matched"]) else 1
    meta_path = Path(a.outdir) / "meta.json"
    if not meta_path.exists():
        print(f"verify: 缺少 {meta_path}，请先运行 cta run", file=sys.stderr)
        return 2
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    digest = sha256_of(Path(a.input))
    print(f"verify: 输入 sha256 {digest}")
    print(f"verify: 记录 sha256 {meta['input_sha256']}")
    if digest != meta["input_sha256"]:
        print("verify: ✗ 输入与上次运行不一致，结果不可直接复用", file=sys.stderr)
        return 1
    p = meta.get("parity", {})
    print(f"verify: ✓ 输入一致；上次运行 {meta['clean_rows']:,} 行有效记录，"
          f"SQL 交叉校验 {'通过' if p.get('matched') else '未通过'}（{p.get('groups', 0):,} 组）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
