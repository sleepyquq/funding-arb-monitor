import unittest
from datetime import datetime

from funding_arb_monitor.db import connect, init_db, insert_opportunity
from funding_arb_monitor.models import OpportunitySnapshot
from funding_arb_monitor.report import build_daily_report, local_day_bounds_ms


def snapshot(
    ts_ms: int,
    funding_rate: float,
    gross_basis_bps: float,
    funding_bps: float,
    fee_bps: float,
    slippage_bps: float,
    net_bps: float,
    is_executable: bool,
) -> OpportunitySnapshot:
    return OpportunitySnapshot(
        exchange="binance",
        symbol="BTC",
        observed_ts_ms=ts_ms,
        spot_ask=100.0,
        spot_ask_qty=20.0,
        perp_bid=101.0,
        perp_bid_qty=20.0,
        funding_rate=funding_rate,
        gross_basis_bps=gross_basis_bps,
        funding_bps=funding_bps,
        fee_bps=fee_bps,
        slippage_bps=slippage_bps,
        net_bps=net_bps,
        notional_usdt=1000.0,
        spot_depth_usdt=2000.0,
        perp_depth_usdt=2000.0,
        is_executable=is_executable,
        reason="测试样本",
    )


class DailyReportTest(unittest.TestCase):
    def test_daily_report_counts_filters_and_rates(self):
        conn = connect(":memory:")
        init_db(conn)
        report_date = datetime.now().astimezone().date()
        start_ms, _ = local_day_bounds_ms(report_date)
        ts = start_ms + 60_000

        insert_opportunity(
            conn,
            snapshot(ts, 0.0002, 40.0, 2.0, 30.0, 8.0, 4.0, True),
        )
        insert_opportunity(
            conn,
            snapshot(ts + 1, -0.0001, 50.0, -1.0, 30.0, 8.0, 11.0, False),
        )
        insert_opportunity(
            conn,
            snapshot(ts + 2, 0.0001, 10.0, 1.0, 30.0, 8.0, -27.0, False),
        )
        insert_opportunity(
            conn,
            snapshot(ts + 3, 0.0003, 35.0, 3.0, 30.0, 10.0, -2.0, False),
        )

        report = build_daily_report(conn, report_date)
        self.assertEqual(report.scan_count, 4)
        self.assertEqual(report.positive_funding_count, 3)
        self.assertEqual(report.non_positive_funding_count, 1)
        self.assertEqual(report.open_condition_count, 1)
        self.assertEqual(report.fee_filtered_count, 1)
        self.assertEqual(report.volatility_filtered_count, 1)
        self.assertAlmostEqual(report.max_funding_rate, 0.0003)
        self.assertAlmostEqual(report.avg_funding_rate, 0.000125)


if __name__ == "__main__":
    unittest.main()
