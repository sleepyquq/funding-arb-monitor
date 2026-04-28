from __future__ import annotations

import argparse
from pathlib import Path

from .collector import CollectOptions, run_collect
from .config import DEFAULT_DB_PATH, parse_symbols
from .db import connect, init_db, latest_opportunities
from .doctor import run_doctor
from .report import run_daily_report
from .safety import scan_for_forbidden_terms
from .simulator import SimOptions, run_simulation
from .timeutil import fmt_ms


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funding-arb-monitor",
        description="只读加密货币期现套利监控与模拟工具",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="诊断网络、公开 API 和 SQLite")
    doctor.add_argument("--timeout", type=float, default=10.0, help="单项网络超时秒数")
    doctor.add_argument("--proxy", default=None, help="HTTP 代理地址，例如 http://127.0.0.1:7897")

    collect = sub.add_parser("collect", help="启动只读行情采集")
    collect.add_argument("--symbols", default=None, help="逗号分隔币种，默认 BTC,ETH,SOL,BNB,XRP")
    collect.add_argument("--duration-seconds", type=int, default=None, help="运行秒数，默认一直运行")
    collect.add_argument("--interval-seconds", type=float, default=5.0, help="REST 兜底轮询间隔")
    collect.add_argument("--funding-interval-seconds", type=float, default=60.0, help="资金费率刷新间隔")
    collect.add_argument("--no-websocket", action="store_true", help="禁用 WebSocket，只用 REST")
    collect.add_argument("--notional-usdt", type=float, default=1000.0, help="机会评估名义本金")
    collect.add_argument("--slippage-bps", type=float, default=8.0, help="保守滑点缓冲 bps")
    collect.add_argument("--min-net-bps", type=float, default=0.0, help="可执行净收益阈值 bps")
    collect.add_argument("--max-drain-items", type=int, default=10000, help="每个循环最多批量写入多少条 WebSocket 行情")
    collect.add_argument("--snapshot-interval-seconds", type=float, default=5.0, help="机会快照计算间隔")
    collect.add_argument("--proxy", default=None, help="HTTP 代理地址，例如 http://127.0.0.1:7897")

    opp = sub.add_parser("opportunities", help="展示最新机会快照")
    opp.add_argument("--limit", type=int, default=20, help="展示条数")

    sim = sub.add_parser("simulate", help="基于历史机会快照做保守模拟")
    sim.add_argument("--capital-usdt", type=float, default=1000.0, help="模拟本金")
    sim.add_argument("--noise-std-bps", type=float, default=3.0, help="高斯噪声标准差 bps")
    sim.add_argument("--seed", type=int, default=42, help="随机种子")
    sim.add_argument("--min-net-bps", type=float, default=0.0, help="参与模拟的最低净收益 bps")
    sim.add_argument("--limit", type=int, default=1000, help="最多模拟多少条机会")

    report = sub.add_parser("daily-report", help="生成指定日期的扫描统计日报")
    report.add_argument("--date", default=None, help="统计日期，格式 YYYY-MM-DD，默认今天")
    report.add_argument("--min-net-bps", type=float, default=0.0, help="过滤统计使用的净收益阈值 bps")

    sub.add_parser("safety-scan", help="扫描代码中是否出现真实交易高风险调用名")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "doctor":
        run_doctor(args.db, timeout=args.timeout, proxy_url=args.proxy)
    elif args.command == "collect":
        run_collect(
            CollectOptions(
                db_path=args.db,
                symbols=parse_symbols(args.symbols),
                duration_seconds=args.duration_seconds,
                poll_interval_seconds=args.interval_seconds,
                funding_interval_seconds=args.funding_interval_seconds,
                use_websocket=not args.no_websocket,
                notional_usdt=args.notional_usdt,
                slippage_buffer_bps=args.slippage_bps,
                min_net_bps=args.min_net_bps,
                max_drain_items=args.max_drain_items,
                snapshot_interval_seconds=args.snapshot_interval_seconds,
                proxy_url=args.proxy,
            )
        )
    elif args.command == "opportunities":
        print_opportunities(args.db, args.limit)
    elif args.command == "simulate":
        summary = run_simulation(
            SimOptions(
                db_path=args.db,
                capital_usdt=args.capital_usdt,
                noise_std_bps=args.noise_std_bps,
                seed=args.seed,
                min_net_bps=args.min_net_bps,
                limit=args.limit,
            )
        )
        print(
            f"模拟完成：run_id={summary.run_id}, 交易数={summary.trade_count}, "
            f"总PnL={summary.total_pnl_usdt:.4f} USDT, 平均实现={summary.avg_realized_bps:.2f} bps"
        )
    elif args.command == "daily-report":
        run_daily_report(args.db, date_text=args.date, min_net_bps=args.min_net_bps)
    elif args.command == "safety-scan":
        root = Path(__file__).resolve().parent.parent
        findings = scan_for_forbidden_terms(root)
        if findings:
            print("安全扫描失败：发现高风险真实交易调用名。")
            for item in findings:
                print(f"{item.path}:{item.line_no}: {item.term}: {item.line}")
            raise SystemExit(1)
        print("安全扫描通过：未发现真实交易高风险调用名。")
    else:
        parser.error("未知命令")


def print_opportunities(db_path: str, limit: int) -> None:
    conn = connect(db_path)
    init_db(conn)
    rows = latest_opportunities(conn, limit=limit)
    conn.close()
    if not rows:
        print("暂无机会快照。请先运行 collect 采集数据。")
        return
    print("时间                交易所   币种   净收益bps   资金bps   基差bps   可执行   原因")
    for row in rows:
        executable = "是" if row["is_executable"] else "否"
        print(
            f"{fmt_ms(row['observed_ts_ms']):<19} {row['exchange']:<8} {row['symbol']:<5} "
            f"{row['net_bps']:>9.2f} {row['funding_bps']:>8.2f} "
            f"{row['gross_basis_bps']:>8.2f} {executable:<6} {row['reason']}"
        )
