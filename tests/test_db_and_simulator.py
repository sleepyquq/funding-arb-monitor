import shutil
import unittest
import uuid
from pathlib import Path

from funding_arb_monitor.config import FeeConfig, RiskConfig
from funding_arb_monitor.db import (
    connect,
    init_db,
    insert_funding_rate,
    insert_market_tick,
    insert_opportunity,
    latest_funding_rate,
    latest_market_tick,
    latest_opportunities,
)
from funding_arb_monitor.models import FundingRate, MarketTick
from funding_arb_monitor.opportunity import calculate_opportunity
from funding_arb_monitor.simulator import SimOptions, run_simulation


class DbAndSimulatorTest(unittest.TestCase):
    def test_sqlite_round_trip_and_simulation_seed(self):
        tmp = Path(__file__).resolve().parent.parent / ".test-tmp" / uuid.uuid4().hex
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            db_path = str(tmp / "monitor.sqlite3")
            conn = connect(db_path)
            init_db(conn)
            spot = MarketTick("binance", "BTC", "spot", 99, 20, 100, 20, 1000)
            perp = MarketTick("binance", "BTC", "perp", 102, 20, 103, 20, 1000)
            funding = FundingRate("binance", "BTC", 0.0001, 1000)
            insert_market_tick(conn, spot)
            insert_market_tick(conn, perp)
            insert_funding_rate(conn, funding)

            loaded_spot = latest_market_tick(conn, "binance", "BTC", "spot")
            loaded_perp = latest_market_tick(conn, "binance", "BTC", "perp")
            loaded_funding = latest_funding_rate(conn, "binance", "BTC")
            self.assertIsNotNone(loaded_spot)
            self.assertIsNotNone(loaded_perp)
            self.assertIsNotNone(loaded_funding)

            item = calculate_opportunity(
                "binance",
                "BTC",
                loaded_spot,
                loaded_perp,
                loaded_funding.funding_rate,
                FeeConfig(0.001, 0.0005),
                RiskConfig(notional_usdt=1000, slippage_buffer_bps=8),
                observed_ts_ms=1000,
            )
            insert_opportunity(conn, item)
            self.assertEqual(len(latest_opportunities(conn)), 1)
            conn.close()

            first = run_simulation(SimOptions(db_path=db_path, seed=7, noise_std_bps=2))
            second = run_simulation(SimOptions(db_path=db_path, seed=7, noise_std_bps=2))
            self.assertEqual(first.trade_count, 1)
            self.assertAlmostEqual(first.total_pnl_usdt, second.total_pnl_usdt)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
