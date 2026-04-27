from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable

from .config import binance_symbol, okx_spot_inst_id, okx_swap_inst_id
from .models import FundingRate, InstrumentSpec, MarketTick
from .net import NetworkError, http_json
from .timeutil import now_ms


def _raw_json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _to_float(value: object, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    return float(value)


def _to_int(value: object, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    return int(float(value))


@dataclass(frozen=True)
class ExchangeAdapter:
    name: str

    def fetch_spot_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        raise NotImplementedError

    def fetch_perp_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        raise NotImplementedError

    def fetch_funding_rate(self, symbol: str, timeout: float = 10.0) -> FundingRate:
        raise NotImplementedError

    def fetch_instrument_specs(
        self, symbols: Iterable[str], timeout: float = 10.0
    ) -> list[InstrumentSpec]:
        return []


class BinanceAdapter(ExchangeAdapter):
    def __init__(self) -> None:
        super().__init__(name="binance")

    def fetch_spot_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        inst = binance_symbol(symbol)
        data = http_json(
            f"https://api.binance.com/api/v3/ticker/bookTicker?symbol={inst}",
            timeout=timeout,
        )
        assert isinstance(data, dict)
        received = now_ms()
        return MarketTick(
            exchange=self.name,
            symbol=symbol,
            market_type="spot",
            bid_price=float(data["bidPrice"]),
            bid_qty=float(data["bidQty"]),
            ask_price=float(data["askPrice"]),
            ask_qty=float(data["askQty"]),
            received_ts_ms=received,
            raw_json=_raw_json(data),
        )

    def fetch_perp_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        inst = binance_symbol(symbol)
        data = http_json(
            f"https://fapi.binance.com/fapi/v1/ticker/bookTicker?symbol={inst}",
            timeout=timeout,
        )
        assert isinstance(data, dict)
        received = now_ms()
        return MarketTick(
            exchange=self.name,
            symbol=symbol,
            market_type="perp",
            bid_price=float(data["bidPrice"]),
            bid_qty=float(data["bidQty"]),
            ask_price=float(data["askPrice"]),
            ask_qty=float(data["askQty"]),
            received_ts_ms=received,
            exchange_ts_ms=_to_int(data.get("time")),
            raw_json=_raw_json(data),
        )

    def fetch_funding_rate(self, symbol: str, timeout: float = 10.0) -> FundingRate:
        inst = binance_symbol(symbol)
        data = http_json(
            f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={inst}",
            timeout=timeout,
        )
        assert isinstance(data, dict)
        return FundingRate(
            exchange=self.name,
            symbol=symbol,
            funding_rate=float(data.get("lastFundingRate", 0.0)),
            next_funding_time_ms=_to_int(data.get("nextFundingTime")),
            mark_price=_to_float(data.get("markPrice")),
            index_price=_to_float(data.get("indexPrice")),
            received_ts_ms=now_ms(),
            raw_json=_raw_json(data),
        )

    def fetch_instrument_specs(
        self, symbols: Iterable[str], timeout: float = 10.0
    ) -> list[InstrumentSpec]:
        received = now_ms()
        specs: list[InstrumentSpec] = []
        for symbol in symbols:
            specs.append(
                InstrumentSpec(
                    exchange=self.name,
                    symbol=symbol,
                    market_type="spot",
                    instrument_id=binance_symbol(symbol),
                    received_ts_ms=received,
                )
            )
            specs.append(
                InstrumentSpec(
                    exchange=self.name,
                    symbol=symbol,
                    market_type="perp",
                    instrument_id=binance_symbol(symbol),
                    contract_value=1.0,
                    contract_value_currency=symbol,
                    received_ts_ms=received,
                )
            )
        return specs


class OKXAdapter(ExchangeAdapter):
    def __init__(self) -> None:
        super().__init__(name="okx")

    def _okx_data(self, url: str, timeout: float) -> dict:
        payload = http_json(url, timeout=timeout)
        if not isinstance(payload, dict):
            raise NetworkError("OKX 返回结构不是对象")
        code = str(payload.get("code", ""))
        if code != "0":
            raise NetworkError(f"OKX code={code}, msg={payload.get('msg')}")
        rows = payload.get("data") or []
        if not rows:
            raise NetworkError("OKX 返回 data 为空")
        row = rows[0]
        if not isinstance(row, dict):
            raise NetworkError("OKX data[0] 不是对象")
        return row

    def fetch_spot_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        inst = okx_spot_inst_id(symbol)
        data = self._okx_data(
            f"https://www.okx.com/api/v5/market/ticker?instId={inst}",
            timeout,
        )
        received = now_ms()
        return MarketTick(
            exchange=self.name,
            symbol=symbol,
            market_type="spot",
            bid_price=float(data["bidPx"]),
            bid_qty=float(data["bidSz"]),
            ask_price=float(data["askPx"]),
            ask_qty=float(data["askSz"]),
            exchange_ts_ms=_to_int(data.get("ts")),
            received_ts_ms=received,
            raw_json=_raw_json(data),
        )

    def fetch_perp_tick(self, symbol: str, timeout: float = 10.0) -> MarketTick:
        inst = okx_swap_inst_id(symbol)
        data = self._okx_data(
            f"https://www.okx.com/api/v5/market/ticker?instId={inst}",
            timeout,
        )
        received = now_ms()
        return MarketTick(
            exchange=self.name,
            symbol=symbol,
            market_type="perp",
            bid_price=float(data["bidPx"]),
            bid_qty=float(data["bidSz"]),
            ask_price=float(data["askPx"]),
            ask_qty=float(data["askSz"]),
            exchange_ts_ms=_to_int(data.get("ts")),
            received_ts_ms=received,
            raw_json=_raw_json(data),
        )

    def fetch_funding_rate(self, symbol: str, timeout: float = 10.0) -> FundingRate:
        inst = okx_swap_inst_id(symbol)
        data = self._okx_data(
            f"https://www.okx.com/api/v5/public/funding-rate?instId={inst}",
            timeout,
        )
        mark_price = None
        index_price = None
        try:
            mark = self._okx_data(
                f"https://www.okx.com/api/v5/public/mark-price?instType=SWAP&instId={inst}",
                timeout,
            )
            mark_price = _to_float(mark.get("markPx"))
        except NetworkError:
            mark_price = None
        try:
            index_inst = okx_spot_inst_id(symbol)
            index = self._okx_data(
                f"https://www.okx.com/api/v5/market/index-tickers?instId={index_inst}",
                timeout,
            )
            index_price = _to_float(index.get("idxPx"))
        except NetworkError:
            index_price = None
        return FundingRate(
            exchange=self.name,
            symbol=symbol,
            funding_rate=float(data.get("fundingRate", 0.0)),
            next_funding_time_ms=_to_int(data.get("nextFundingTime") or data.get("fundingTime")),
            mark_price=mark_price,
            index_price=index_price,
            received_ts_ms=now_ms(),
            raw_json=_raw_json(data),
        )

    def fetch_instrument_specs(
        self, symbols: Iterable[str], timeout: float = 10.0
    ) -> list[InstrumentSpec]:
        received = now_ms()
        specs: list[InstrumentSpec] = []
        for symbol in symbols:
            spot_inst = okx_spot_inst_id(symbol)
            specs.append(
                InstrumentSpec(
                    exchange=self.name,
                    symbol=symbol,
                    market_type="spot",
                    instrument_id=spot_inst,
                    received_ts_ms=received,
                )
            )
            swap_inst = okx_swap_inst_id(symbol)
            try:
                row = self._okx_data(
                    f"https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId={swap_inst}",
                    timeout,
                )
                specs.append(
                    InstrumentSpec(
                        exchange=self.name,
                        symbol=symbol,
                        market_type="perp",
                        instrument_id=swap_inst,
                        contract_value=_to_float(row.get("ctVal")),
                        contract_value_currency=row.get("ctValCcy"),
                        lot_size=_to_float(row.get("lotSz")),
                        tick_size=_to_float(row.get("tickSz")),
                        received_ts_ms=received,
                        raw_json=_raw_json(row),
                    )
                )
            except NetworkError:
                specs.append(
                    InstrumentSpec(
                        exchange=self.name,
                        symbol=symbol,
                        market_type="perp",
                        instrument_id=swap_inst,
                        received_ts_ms=received,
                    )
                )
        return specs


def all_adapters() -> list[ExchangeAdapter]:
    return [BinanceAdapter(), OKXAdapter()]
