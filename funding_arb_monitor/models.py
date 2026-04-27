from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MarketTick:
    exchange: str
    symbol: str
    market_type: str
    bid_price: float
    bid_qty: float
    ask_price: float
    ask_qty: float
    received_ts_ms: int
    exchange_ts_ms: int | None = None
    raw_json: str | None = None


@dataclass(frozen=True)
class FundingRate:
    exchange: str
    symbol: str
    funding_rate: float
    received_ts_ms: int
    next_funding_time_ms: int | None = None
    mark_price: float | None = None
    index_price: float | None = None
    raw_json: str | None = None


@dataclass(frozen=True)
class InstrumentSpec:
    exchange: str
    symbol: str
    market_type: str
    instrument_id: str
    contract_value: float | None = None
    contract_value_currency: str | None = None
    lot_size: float | None = None
    tick_size: float | None = None
    received_ts_ms: int | None = None
    raw_json: str | None = None


@dataclass(frozen=True)
class OpportunitySnapshot:
    exchange: str
    symbol: str
    observed_ts_ms: int
    spot_ask: float
    spot_ask_qty: float
    perp_bid: float
    perp_bid_qty: float
    funding_rate: float
    gross_basis_bps: float
    funding_bps: float
    fee_bps: float
    slippage_bps: float
    net_bps: float
    notional_usdt: float
    spot_depth_usdt: float
    perp_depth_usdt: float
    is_executable: bool
    reason: str


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str
