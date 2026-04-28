from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import FundingRate, InstrumentSpec, MarketTick, OpportunitySnapshot


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS market_ticks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market_type TEXT NOT NULL,
    bid_price REAL NOT NULL,
    bid_qty REAL NOT NULL,
    ask_price REAL NOT NULL,
    ask_qty REAL NOT NULL,
    exchange_ts_ms INTEGER,
    received_ts_ms INTEGER NOT NULL,
    raw_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_market_ticks_latest
ON market_ticks(exchange, symbol, market_type, received_ts_ms DESC);

CREATE TABLE IF NOT EXISTS funding_rates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    funding_rate REAL NOT NULL,
    next_funding_time_ms INTEGER,
    mark_price REAL,
    index_price REAL,
    received_ts_ms INTEGER NOT NULL,
    raw_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_funding_rates_latest
ON funding_rates(exchange, symbol, received_ts_ms DESC);

CREATE TABLE IF NOT EXISTS instrument_specs (
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    market_type TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    contract_value REAL,
    contract_value_currency TEXT,
    lot_size REAL,
    tick_size REAL,
    received_ts_ms INTEGER,
    raw_json TEXT,
    PRIMARY KEY(exchange, symbol, market_type)
);

CREATE TABLE IF NOT EXISTS opportunity_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    observed_ts_ms INTEGER NOT NULL,
    spot_ask REAL NOT NULL,
    spot_ask_qty REAL NOT NULL,
    perp_bid REAL NOT NULL,
    perp_bid_qty REAL NOT NULL,
    funding_rate REAL NOT NULL,
    gross_basis_bps REAL NOT NULL,
    funding_bps REAL NOT NULL,
    fee_bps REAL NOT NULL,
    slippage_bps REAL NOT NULL,
    net_bps REAL NOT NULL,
    notional_usdt REAL NOT NULL,
    spot_depth_usdt REAL NOT NULL,
    perp_depth_usdt REAL NOT NULL,
    is_executable INTEGER NOT NULL,
    reason TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_opportunity_latest
ON opportunity_snapshots(exchange, symbol, observed_ts_ms DESC);

CREATE TABLE IF NOT EXISTS sim_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_ts_ms INTEGER NOT NULL,
    capital_usdt REAL NOT NULL,
    noise_std_bps REAL NOT NULL,
    seed INTEGER NOT NULL,
    min_net_bps REAL NOT NULL,
    trade_count INTEGER NOT NULL,
    total_pnl_usdt REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS sim_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    opportunity_id INTEGER NOT NULL,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    observed_ts_ms INTEGER NOT NULL,
    base_net_bps REAL NOT NULL,
    noise_bps REAL NOT NULL,
    realized_bps REAL NOT NULL,
    pnl_usdt REAL NOT NULL,
    FOREIGN KEY(run_id) REFERENCES sim_runs(id)
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def insert_market_tick(conn: sqlite3.Connection, tick: MarketTick) -> None:
    conn.execute(
        """
        INSERT INTO market_ticks (
            exchange, symbol, market_type, bid_price, bid_qty, ask_price, ask_qty,
            exchange_ts_ms, received_ts_ms, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            tick.exchange,
            tick.symbol,
            tick.market_type,
            tick.bid_price,
            tick.bid_qty,
            tick.ask_price,
            tick.ask_qty,
            tick.exchange_ts_ms,
            tick.received_ts_ms,
            tick.raw_json,
        ),
    )


def insert_market_ticks(conn: sqlite3.Connection, ticks: Iterable[MarketTick]) -> int:
    rows = [
        (
            tick.exchange,
            tick.symbol,
            tick.market_type,
            tick.bid_price,
            tick.bid_qty,
            tick.ask_price,
            tick.ask_qty,
            tick.exchange_ts_ms,
            tick.received_ts_ms,
            tick.raw_json,
        )
        for tick in ticks
    ]
    count = len(rows)
    if count:
        conn.executemany(
            """
            INSERT INTO market_ticks (
                exchange, symbol, market_type, bid_price, bid_qty, ask_price, ask_qty,
                exchange_ts_ms, received_ts_ms, raw_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return count


def insert_funding_rate(conn: sqlite3.Connection, rate: FundingRate) -> None:
    conn.execute(
        """
        INSERT INTO funding_rates (
            exchange, symbol, funding_rate, next_funding_time_ms, mark_price,
            index_price, received_ts_ms, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            rate.exchange,
            rate.symbol,
            rate.funding_rate,
            rate.next_funding_time_ms,
            rate.mark_price,
            rate.index_price,
            rate.received_ts_ms,
            rate.raw_json,
        ),
    )
    conn.commit()


def upsert_instrument_spec(conn: sqlite3.Connection, spec: InstrumentSpec) -> None:
    conn.execute(
        """
        INSERT INTO instrument_specs (
            exchange, symbol, market_type, instrument_id, contract_value,
            contract_value_currency, lot_size, tick_size, received_ts_ms, raw_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(exchange, symbol, market_type) DO UPDATE SET
            instrument_id = excluded.instrument_id,
            contract_value = excluded.contract_value,
            contract_value_currency = excluded.contract_value_currency,
            lot_size = excluded.lot_size,
            tick_size = excluded.tick_size,
            received_ts_ms = excluded.received_ts_ms,
            raw_json = excluded.raw_json
        """,
        (
            spec.exchange,
            spec.symbol,
            spec.market_type,
            spec.instrument_id,
            spec.contract_value,
            spec.contract_value_currency,
            spec.lot_size,
            spec.tick_size,
            spec.received_ts_ms,
            spec.raw_json,
        ),
    )
    conn.commit()


def insert_opportunity(conn: sqlite3.Connection, item: OpportunitySnapshot) -> int:
    cur = conn.execute(
        """
        INSERT INTO opportunity_snapshots (
            exchange, symbol, observed_ts_ms, spot_ask, spot_ask_qty, perp_bid,
            perp_bid_qty, funding_rate, gross_basis_bps, funding_bps, fee_bps,
            slippage_bps, net_bps, notional_usdt, spot_depth_usdt, perp_depth_usdt,
            is_executable, reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item.exchange,
            item.symbol,
            item.observed_ts_ms,
            item.spot_ask,
            item.spot_ask_qty,
            item.perp_bid,
            item.perp_bid_qty,
            item.funding_rate,
            item.gross_basis_bps,
            item.funding_bps,
            item.fee_bps,
            item.slippage_bps,
            item.net_bps,
            item.notional_usdt,
            item.spot_depth_usdt,
            item.perp_depth_usdt,
            int(item.is_executable),
            item.reason,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def insert_opportunities(conn: sqlite3.Connection, items: Iterable[OpportunitySnapshot]) -> int:
    rows = [
        (
            item.exchange,
            item.symbol,
            item.observed_ts_ms,
            item.spot_ask,
            item.spot_ask_qty,
            item.perp_bid,
            item.perp_bid_qty,
            item.funding_rate,
            item.gross_basis_bps,
            item.funding_bps,
            item.fee_bps,
            item.slippage_bps,
            item.net_bps,
            item.notional_usdt,
            item.spot_depth_usdt,
            item.perp_depth_usdt,
            int(item.is_executable),
            item.reason,
        )
        for item in items
    ]
    count = len(rows)
    if count:
        conn.executemany(
            """
            INSERT INTO opportunity_snapshots (
                exchange, symbol, observed_ts_ms, spot_ask, spot_ask_qty, perp_bid,
                perp_bid_qty, funding_rate, gross_basis_bps, funding_bps, fee_bps,
                slippage_bps, net_bps, notional_usdt, spot_depth_usdt, perp_depth_usdt,
                is_executable, reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return count


def latest_market_tick(
    conn: sqlite3.Connection, exchange: str, symbol: str, market_type: str
) -> MarketTick | None:
    row = conn.execute(
        """
        SELECT * FROM market_ticks
        WHERE exchange = ? AND symbol = ? AND market_type = ?
        ORDER BY received_ts_ms DESC LIMIT 1
        """,
        (exchange, symbol, market_type),
    ).fetchone()
    if row is None:
        return None
    return MarketTick(
        exchange=row["exchange"],
        symbol=row["symbol"],
        market_type=row["market_type"],
        bid_price=row["bid_price"],
        bid_qty=row["bid_qty"],
        ask_price=row["ask_price"],
        ask_qty=row["ask_qty"],
        exchange_ts_ms=row["exchange_ts_ms"],
        received_ts_ms=row["received_ts_ms"],
        raw_json=row["raw_json"],
    )


def latest_funding_rate(conn: sqlite3.Connection, exchange: str, symbol: str) -> FundingRate | None:
    row = conn.execute(
        """
        SELECT * FROM funding_rates
        WHERE exchange = ? AND symbol = ?
        ORDER BY received_ts_ms DESC LIMIT 1
        """,
        (exchange, symbol),
    ).fetchone()
    if row is None:
        return None
    return FundingRate(
        exchange=row["exchange"],
        symbol=row["symbol"],
        funding_rate=row["funding_rate"],
        next_funding_time_ms=row["next_funding_time_ms"],
        mark_price=row["mark_price"],
        index_price=row["index_price"],
        received_ts_ms=row["received_ts_ms"],
        raw_json=row["raw_json"],
    )


def get_instrument_spec(
    conn: sqlite3.Connection, exchange: str, symbol: str, market_type: str
) -> InstrumentSpec | None:
    row = conn.execute(
        """
        SELECT * FROM instrument_specs
        WHERE exchange = ? AND symbol = ? AND market_type = ?
        """,
        (exchange, symbol, market_type),
    ).fetchone()
    if row is None:
        return None
    return InstrumentSpec(
        exchange=row["exchange"],
        symbol=row["symbol"],
        market_type=row["market_type"],
        instrument_id=row["instrument_id"],
        contract_value=row["contract_value"],
        contract_value_currency=row["contract_value_currency"],
        lot_size=row["lot_size"],
        tick_size=row["tick_size"],
        received_ts_ms=row["received_ts_ms"],
        raw_json=row["raw_json"],
    )


def latest_opportunities(conn: sqlite3.Connection, limit: int = 20) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT o.*
            FROM opportunity_snapshots o
            JOIN (
                SELECT exchange, symbol, MAX(observed_ts_ms) AS max_ts
                FROM opportunity_snapshots
                GROUP BY exchange, symbol
            ) latest
              ON latest.exchange = o.exchange
             AND latest.symbol = o.symbol
             AND latest.max_ts = o.observed_ts_ms
            ORDER BY o.net_bps DESC
            LIMIT ?
            """,
            (limit,),
        )
    )


def row_to_json(row: sqlite3.Row) -> str:
    return json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
