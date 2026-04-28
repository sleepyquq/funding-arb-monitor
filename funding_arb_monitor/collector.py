from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Iterable

from .config import EXCHANGE_FEES, RiskConfig, binance_symbol, okx_spot_inst_id, okx_swap_inst_id
from .db import (
    connect,
    get_instrument_spec,
    init_db,
    insert_funding_rate,
    insert_market_ticks,
    insert_opportunities,
    latest_funding_rate,
    latest_market_tick,
    latest_opportunities,
    upsert_instrument_spec,
)
from .exchanges import ExchangeAdapter, all_adapters
from .models import MarketTick
from .net import configure_proxy_env
from .opportunity import calculate_opportunity
from .timeutil import fmt_ms, now_ms
from .ws_client import SimpleWebSocket


@dataclass(frozen=True)
class CollectOptions:
    db_path: str
    symbols: tuple[str, ...]
    duration_seconds: int | None = None
    poll_interval_seconds: float = 5.0
    funding_interval_seconds: float = 60.0
    use_websocket: bool = True
    notional_usdt: float = 1000.0
    slippage_buffer_bps: float = 8.0
    min_net_bps: float = 0.0
    max_drain_items: int = 10000
    snapshot_interval_seconds: float = 5.0
    proxy_url: str | None = None


def run_collect(options: CollectOptions) -> None:
    configure_proxy_env(options.proxy_url)
    conn = connect(options.db_path)
    init_db(conn)
    adapters = all_adapters()
    risk = RiskConfig(
        notional_usdt=options.notional_usdt,
        slippage_buffer_bps=options.slippage_buffer_bps,
        min_net_bps=options.min_net_bps,
    )
    tick_queue: queue.Queue[MarketTick] = queue.Queue()
    stop_event = threading.Event()
    threads: list[threading.Thread] = []

    print("初始化交易所合约信息与资金费率...")
    refresh_instruments(conn, adapters, options.symbols)
    refresh_funding(conn, adapters, options.symbols)

    if options.use_websocket:
        threads = start_websocket_threads(options.symbols, tick_queue, stop_event, options.proxy_url)
        print(f"已启动 {len(threads)} 个 WebSocket 线程；REST 会继续作为兜底轮询。")
    else:
        print("已禁用 WebSocket，仅使用 REST 轮询。")

    started = time.monotonic()
    last_rest_poll = 0.0
    last_funding_poll = 0.0
    last_snapshot = 0.0
    last_print = 0.0
    try:
        while True:
            elapsed = time.monotonic() - started
            if options.duration_seconds is not None and elapsed >= options.duration_seconds:
                break

            drained = drain_tick_queue(conn, tick_queue, max_items=options.max_drain_items)
            now = time.monotonic()
            if now - last_rest_poll >= options.poll_interval_seconds:
                rest_count = poll_rest_ticks(conn, adapters, options.symbols)
                last_rest_poll = now
            else:
                rest_count = 0
            if now - last_funding_poll >= options.funding_interval_seconds:
                refresh_funding(conn, adapters, options.symbols)
                last_funding_poll = now

            if now - last_snapshot >= options.snapshot_interval_seconds:
                snapshot_count = calculate_all_opportunities(conn, adapters, options.symbols, risk)
                last_snapshot = now
            else:
                snapshot_count = 0
            if now - last_print >= max(5.0, options.poll_interval_seconds):
                print_status(conn, drained + rest_count, snapshot_count)
                last_print = now
            time.sleep(0.5)
    finally:
        stop_event.set()
        for thread in threads:
            thread.join(timeout=2.0)
        flushed = drain_remaining_ticks(conn, tick_queue, max_items=options.max_drain_items)
        if flushed:
            print(f"退出前已补写剩余 WebSocket 行情 {flushed} 条。")
        conn.close()
        print("采集器已停止。")


def refresh_instruments(
    conn, adapters: Iterable[ExchangeAdapter], symbols: tuple[str, ...]
) -> None:
    for adapter in adapters:
        try:
            for spec in adapter.fetch_instrument_specs(symbols):
                upsert_instrument_spec(conn, spec)
        except Exception as exc:
            print(f"[警告] {adapter.name} 合约信息刷新失败：{exc}")


def refresh_funding(
    conn, adapters: Iterable[ExchangeAdapter], symbols: tuple[str, ...]
) -> None:
    for adapter in adapters:
        for symbol in symbols:
            try:
                insert_funding_rate(conn, adapter.fetch_funding_rate(symbol))
            except Exception as exc:
                print(f"[警告] {adapter.name} {symbol} 资金费率刷新失败：{exc}")


def poll_rest_ticks(
    conn, adapters: Iterable[ExchangeAdapter], symbols: tuple[str, ...]
) -> int:
    ticks: list[MarketTick] = []
    for adapter in adapters:
        for symbol in symbols:
            try:
                ticks.append(adapter.fetch_spot_tick(symbol))
            except Exception as exc:
                print(f"[警告] {adapter.name} {symbol} 现货行情 REST 获取失败：{exc}")
            try:
                ticks.append(adapter.fetch_perp_tick(symbol))
            except Exception as exc:
                print(f"[警告] {adapter.name} {symbol} 永续行情 REST 获取失败：{exc}")
    return insert_market_ticks(conn, ticks)


def calculate_all_opportunities(
    conn,
    adapters: Iterable[ExchangeAdapter],
    symbols: tuple[str, ...],
    risk: RiskConfig,
) -> int:
    snapshots = []
    for adapter in adapters:
        fees = EXCHANGE_FEES[adapter.name]
        for symbol in symbols:
            spot = latest_market_tick(conn, adapter.name, symbol, "spot")
            perp = latest_market_tick(conn, adapter.name, symbol, "perp")
            funding = latest_funding_rate(conn, adapter.name, symbol)
            if spot is None or perp is None or funding is None:
                continue
            perp_spec = get_instrument_spec(conn, adapter.name, symbol, "perp")
            snapshot = calculate_opportunity(
                exchange=adapter.name,
                symbol=symbol,
                spot_tick=spot,
                perp_tick=perp,
                funding_rate=funding.funding_rate,
                fees=fees,
                risk=risk,
                perp_spec=perp_spec,
            )
            snapshots.append(snapshot)
    return insert_opportunities(conn, snapshots)


def drain_tick_queue(conn, tick_queue: queue.Queue[MarketTick], max_items: int = 500) -> int:
    ticks: list[MarketTick] = []
    while len(ticks) < max_items:
        try:
            tick = tick_queue.get_nowait()
        except queue.Empty:
            break
        ticks.append(tick)
    return insert_market_ticks(conn, ticks)


def drain_remaining_ticks(
    conn,
    tick_queue: queue.Queue[MarketTick],
    max_items: int = 10000,
) -> int:
    total = 0
    while True:
        count = drain_tick_queue(conn, tick_queue, max_items=max_items)
        if count == 0:
            return total
        total += count


def print_status(conn, tick_count: int, snapshot_count: int) -> None:
    rows = latest_opportunities(conn, limit=5)
    print(f"\n[{fmt_ms(now_ms())}] 新增行情 {tick_count} 条，新增机会快照 {snapshot_count} 条")
    if not rows:
        print("暂无可展示机会，等待行情和资金费率数据齐全。")
        return
    print("交易所   币种   净收益bps   资金bps   基差bps   可执行   原因")
    for row in rows:
        executable = "是" if row["is_executable"] else "否"
        print(
            f"{row['exchange']:<8} {row['symbol']:<5} "
            f"{row['net_bps']:>9.2f} {row['funding_bps']:>8.2f} "
            f"{row['gross_basis_bps']:>8.2f} {executable:<6} {row['reason']}"
        )


def start_websocket_threads(
    symbols: tuple[str, ...],
    tick_queue: queue.Queue[MarketTick],
    stop_event: threading.Event,
    proxy_url: str | None = None,
) -> list[threading.Thread]:
    workers = [
        threading.Thread(
            target=_binance_ws_worker,
            args=("spot", symbols, tick_queue, stop_event, proxy_url),
            daemon=True,
            name="binance-spot-ws",
        ),
        threading.Thread(
            target=_binance_ws_worker,
            args=("perp", symbols, tick_queue, stop_event, proxy_url),
            daemon=True,
            name="binance-perp-ws",
        ),
        threading.Thread(
            target=_okx_ws_worker,
            args=(symbols, tick_queue, stop_event, proxy_url),
            daemon=True,
            name="okx-public-ws",
        ),
    ]
    for worker in workers:
        worker.start()
    return workers


def _binance_ws_worker(
    market_type: str,
    symbols: tuple[str, ...],
    tick_queue: queue.Queue[MarketTick],
    stop_event: threading.Event,
    proxy_url: str | None = None,
) -> None:
    streams = "/".join(f"{binance_symbol(symbol).lower()}@bookTicker" for symbol in symbols)
    if market_type == "spot":
        url = f"wss://stream.binance.com:9443/stream?streams={streams}"
    else:
        url = f"wss://fstream.binance.com/stream?streams={streams}"
    while not stop_event.is_set():
        ws = SimpleWebSocket(url, timeout=15.0, proxy_url=proxy_url)
        try:
            ws.connect()
            while not stop_event.is_set():
                payload = ws.recv_json()
                tick = _parse_binance_ws_tick(payload, market_type)
                if tick:
                    tick_queue.put(tick)
        except Exception as exc:
            if not stop_event.is_set():
                print(f"[警告] Binance {market_type} WebSocket 中断：{exc}")
                time.sleep(5.0)
        finally:
            ws.close()


def _parse_binance_ws_tick(payload: object, market_type: str) -> MarketTick | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data", payload)
    if not isinstance(data, dict) or "s" not in data:
        return None
    inst = str(data["s"])
    if not inst.endswith("USDT"):
        return None
    symbol = inst[:-4]
    return MarketTick(
        exchange="binance",
        symbol=symbol,
        market_type=market_type,
        bid_price=float(data["b"]),
        bid_qty=float(data["B"]),
        ask_price=float(data["a"]),
        ask_qty=float(data["A"]),
        exchange_ts_ms=_maybe_int(data.get("E") or data.get("T")),
        received_ts_ms=now_ms(),
        raw_json=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
    )


def _okx_ws_worker(
    symbols: tuple[str, ...],
    tick_queue: queue.Queue[MarketTick],
    stop_event: threading.Event,
    proxy_url: str | None = None,
) -> None:
    url = "wss://ws.okx.com:8443/ws/v5/public"
    args = []
    for symbol in symbols:
        args.append({"channel": "tickers", "instId": okx_spot_inst_id(symbol)})
        args.append({"channel": "tickers", "instId": okx_swap_inst_id(symbol)})
    while not stop_event.is_set():
        ws = SimpleWebSocket(url, timeout=15.0, proxy_url=proxy_url)
        try:
            ws.connect()
            ws.send_json({"op": "subscribe", "args": args})
            while not stop_event.is_set():
                text = ws.recv_text()
                if text == "ping":
                    ws.send_text("pong")
                    continue
                payload = json.loads(text)
                for tick in _parse_okx_ws_ticks(payload):
                    tick_queue.put(tick)
        except Exception as exc:
            if not stop_event.is_set():
                print(f"[警告] OKX WebSocket 中断：{exc}")
                time.sleep(5.0)
        finally:
            ws.close()


def _parse_okx_ws_ticks(payload: object) -> list[MarketTick]:
    if not isinstance(payload, dict) or "data" not in payload:
        return []
    ticks: list[MarketTick] = []
    for row in payload.get("data") or []:
        if not isinstance(row, dict):
            continue
        inst = str(row.get("instId", ""))
        if inst.endswith("-USDT-SWAP"):
            symbol = inst.replace("-USDT-SWAP", "")
            market_type = "perp"
        elif inst.endswith("-USDT"):
            symbol = inst.replace("-USDT", "")
            market_type = "spot"
        else:
            continue
        ticks.append(
            MarketTick(
                exchange="okx",
                symbol=symbol,
                market_type=market_type,
                bid_price=float(row["bidPx"]),
                bid_qty=float(row["bidSz"]),
                ask_price=float(row["askPx"]),
                ask_qty=float(row["askSz"]),
                exchange_ts_ms=_maybe_int(row.get("ts")),
                received_ts_ms=now_ms(),
                raw_json=json.dumps(row, ensure_ascii=False, separators=(",", ":")),
            )
        )
    return ticks


def _maybe_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    return int(float(value))
