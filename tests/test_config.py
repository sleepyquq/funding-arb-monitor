import unittest

from funding_arb_monitor.config import binance_symbol, okx_spot_inst_id, okx_swap_inst_id, parse_symbols


class ConfigTest(unittest.TestCase):
    def test_symbol_mapping(self):
        self.assertEqual(binance_symbol("btc"), "BTCUSDT")
        self.assertEqual(okx_spot_inst_id("eth"), "ETH-USDT")
        self.assertEqual(okx_swap_inst_id("sol"), "SOL-USDT-SWAP")

    def test_parse_symbols(self):
        self.assertEqual(parse_symbols("btc, eth,,xrp"), ("BTC", "ETH", "XRP"))


if __name__ == "__main__":
    unittest.main()
