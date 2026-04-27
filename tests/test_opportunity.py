import unittest

from funding_arb_monitor.config import FeeConfig, RiskConfig
from funding_arb_monitor.models import InstrumentSpec, MarketTick
from funding_arb_monitor.opportunity import calculate_opportunity, estimate_depth_usdt


def tick(exchange, market_type, bid, bid_qty, ask, ask_qty):
    return MarketTick(
        exchange=exchange,
        symbol="BTC",
        market_type=market_type,
        bid_price=bid,
        bid_qty=bid_qty,
        ask_price=ask,
        ask_qty=ask_qty,
        received_ts_ms=1,
    )


class OpportunityTest(unittest.TestCase):
    def test_net_formula_uses_fees_and_slippage(self):
        spot = tick("binance", "spot", bid=99, bid_qty=20, ask=100, ask_qty=20)
        perp = tick("binance", "perp", bid=102, bid_qty=20, ask=103, ask_qty=20)
        item = calculate_opportunity(
            exchange="binance",
            symbol="BTC",
            spot_tick=spot,
            perp_tick=perp,
            funding_rate=0.0001,
            fees=FeeConfig(spot_taker=0.001, perp_taker=0.0005),
            risk=RiskConfig(notional_usdt=1000, slippage_buffer_bps=8),
            observed_ts_ms=123,
        )
        self.assertAlmostEqual(item.gross_basis_bps, 200.0)
        self.assertAlmostEqual(item.funding_bps, 1.0)
        self.assertAlmostEqual(item.fee_bps, 30.0)
        self.assertAlmostEqual(item.net_bps, 163.0)
        self.assertTrue(item.is_executable)

    def test_negative_funding_is_observation_only(self):
        spot = tick("binance", "spot", bid=99, bid_qty=20, ask=100, ask_qty=20)
        perp = tick("binance", "perp", bid=102, bid_qty=20, ask=103, ask_qty=20)
        item = calculate_opportunity(
            exchange="binance",
            symbol="BTC",
            spot_tick=spot,
            perp_tick=perp,
            funding_rate=-0.0001,
            fees=FeeConfig(spot_taker=0.001, perp_taker=0.0005),
            risk=RiskConfig(notional_usdt=1000, slippage_buffer_bps=8),
            observed_ts_ms=123,
        )
        self.assertFalse(item.is_executable)
        self.assertIn("资金费率非正", item.reason)

    def test_okx_perp_contract_depth(self):
        perp = tick("okx", "perp", bid=100000, bid_qty=10, ask=100010, ask_qty=10)
        spec = InstrumentSpec(
            exchange="okx",
            symbol="BTC",
            market_type="perp",
            instrument_id="BTC-USDT-SWAP",
            contract_value=0.01,
            contract_value_currency="BTC",
        )
        self.assertAlmostEqual(estimate_depth_usdt(perp, "bid", spec), 10000.0)


if __name__ == "__main__":
    unittest.main()
