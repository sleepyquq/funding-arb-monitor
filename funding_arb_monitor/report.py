from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
import sqlite3

from .db import connect, init_db


@dataclass(frozen=True)
class DailyReport:
    report_date: date
    start_ts_ms: int
    end_ts_ms: int
    scan_count: int
    positive_funding_count: int
    non_positive_funding_count: int
    open_condition_count: int
    fee_filtered_count: int
    volatility_filtered_count: int
    max_funding_rate: float | None
    avg_funding_rate: float | None
    min_net_bps: float


def parse_report_date(value: str | None) -> date:
    if value is None:
        return datetime.now().astimezone().date()
    return date.fromisoformat(value)


def local_day_bounds_ms(report_date: date) -> tuple[int, int]:
    local_tz = datetime.now().astimezone().tzinfo
    start = datetime.combine(report_date, time.min, tzinfo=local_tz)
    end = datetime.combine(report_date, time.max, tzinfo=local_tz)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000) + 1


def build_daily_report(
    conn: sqlite3.Connection,
    report_date: date,
    min_net_bps: float = 0.0,
) -> DailyReport:
    start_ms, end_ms = local_day_bounds_ms(report_date)
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS scan_count,
            SUM(CASE WHEN funding_rate > 0 THEN 1 ELSE 0 END) AS positive_funding_count,
            SUM(CASE WHEN funding_rate <= 0 THEN 1 ELSE 0 END) AS non_positive_funding_count,
            SUM(CASE WHEN is_executable = 1 THEN 1 ELSE 0 END) AS open_condition_count,
            SUM(
                CASE
                    WHEN funding_rate > 0
                     AND (gross_basis_bps + funding_bps - fee_bps) <= ?
                    THEN 1 ELSE 0
                END
            ) AS fee_filtered_count,
            SUM(
                CASE
                    WHEN funding_rate > 0
                     AND (gross_basis_bps + funding_bps - fee_bps) > ?
                     AND net_bps <= ?
                    THEN 1 ELSE 0
                END
            ) AS volatility_filtered_count,
            MAX(funding_rate) AS max_funding_rate,
            AVG(funding_rate) AS avg_funding_rate
        FROM opportunity_snapshots
        WHERE observed_ts_ms >= ? AND observed_ts_ms < ?
        """,
        (min_net_bps, min_net_bps, min_net_bps, start_ms, end_ms),
    ).fetchone()
    return DailyReport(
        report_date=report_date,
        start_ts_ms=start_ms,
        end_ts_ms=end_ms,
        scan_count=int(row["scan_count"] or 0),
        positive_funding_count=int(row["positive_funding_count"] or 0),
        non_positive_funding_count=int(row["non_positive_funding_count"] or 0),
        open_condition_count=int(row["open_condition_count"] or 0),
        fee_filtered_count=int(row["fee_filtered_count"] or 0),
        volatility_filtered_count=int(row["volatility_filtered_count"] or 0),
        max_funding_rate=row["max_funding_rate"],
        avg_funding_rate=row["avg_funding_rate"],
        min_net_bps=min_net_bps,
    )


def run_daily_report(
    db_path: str,
    date_text: str | None = None,
    min_net_bps: float = 0.0,
) -> DailyReport:
    report_date = parse_report_date(date_text)
    conn = connect(db_path)
    init_db(conn)
    report = build_daily_report(conn, report_date, min_net_bps=min_net_bps)
    conn.close()
    print_daily_report(report)
    return report


def print_daily_report(report: DailyReport) -> None:
    print(f"统计日期：{report.report_date.isoformat()}")
    print(f"今日扫描次数：{report.scan_count}")
    print(f"正资金费次数：{report.positive_funding_count}")
    print(f"非正资金费次数：{report.non_positive_funding_count}")
    print(f"满足开仓条件次数：{report.open_condition_count}")
    print(f"被手续费过滤次数：{report.fee_filtered_count}")
    print(f"被波动过滤次数：{report.volatility_filtered_count}")
    print(f"最高资金费率：{format_rate(report.max_funding_rate)}")
    print(f"平均资金费率：{format_rate(report.avg_funding_rate)}")
    print()
    print("口径说明：")
    print("- 今日扫描次数来自 opportunity_snapshots，当天每次机会计算记为一次扫描。")
    print("- 被手续费过滤：正资金费样本在扣除手续费后未达到净收益阈值。")
    print("- 被波动过滤：正资金费样本扣费后达标，但扣除波动/滑点缓冲后未达标。")


def format_rate(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.8f} ({value * 100:.4f}%, {value * 10000:.2f} bps)"
