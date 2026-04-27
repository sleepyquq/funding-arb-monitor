from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


DEFAULT_SYMBOLS = ("BTC", "ETH", "SOL", "BNB", "XRP")
DEFAULT_DB_PATH = Path("data") / "funding_arb_monitor.sqlite3"
QUOTE_CCY = "USDT"


@dataclass(frozen=True)
class FeeConfig:
    spot_taker: float
    perp_taker: float


@dataclass(frozen=True)
class RiskConfig:
    notional_usdt: float = 1000.0
    slippage_buffer_bps: float = 8.0
    min_net_bps: float = 0.0


EXCHANGE_FEES = {
    "binance": FeeConfig(spot_taker=0.0010, perp_taker=0.0005),
    "okx": FeeConfig(spot_taker=0.0010, perp_taker=0.0005),
}


def binance_symbol(base: str) -> str:
    return f"{base.upper()}{QUOTE_CCY}"


def okx_spot_inst_id(base: str) -> str:
    return f"{base.upper()}-{QUOTE_CCY}"


def okx_swap_inst_id(base: str) -> str:
    return f"{base.upper()}-{QUOTE_CCY}-SWAP"


def parse_symbols(value: str | None) -> tuple[str, ...]:
    if not value:
        return DEFAULT_SYMBOLS
    symbols = tuple(part.strip().upper() for part in value.split(",") if part.strip())
    return symbols or DEFAULT_SYMBOLS
