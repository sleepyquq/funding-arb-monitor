from __future__ import annotations

import random
from dataclasses import dataclass

from .db import connect, init_db
from .timeutil import now_ms


@dataclass(frozen=True)
class SimOptions:
    db_path: str
    capital_usdt: float = 1000.0
    noise_std_bps: float = 3.0
    seed: int = 42
    min_net_bps: float = 0.0
    limit: int = 1000


@dataclass(frozen=True)
class SimSummary:
    run_id: int
    trade_count: int
    total_pnl_usdt: float
    avg_realized_bps: float


def run_simulation(options: SimOptions) -> SimSummary:
    conn = connect(options.db_path)
    init_db(conn)
    rng = random.Random(options.seed)
    rows = conn.execute(
        """
        SELECT id, exchange, symbol, observed_ts_ms, net_bps
        FROM opportunity_snapshots
        WHERE is_executable = 1 AND net_bps >= ?
        ORDER BY observed_ts_ms ASC
        LIMIT ?
        """,
        (options.min_net_bps, options.limit),
    ).fetchall()

    trade_rows = []
    total_pnl = 0.0
    total_bps = 0.0
    for row in rows:
        noise_bps = rng.gauss(0.0, options.noise_std_bps)
        realized_bps = float(row["net_bps"]) + noise_bps
        pnl = options.capital_usdt * realized_bps / 10000
        total_pnl += pnl
        total_bps += realized_bps
        trade_rows.append((row, noise_bps, realized_bps, pnl))

    cur = conn.execute(
        """
        INSERT INTO sim_runs (
            started_ts_ms, capital_usdt, noise_std_bps, seed, min_net_bps,
            trade_count, total_pnl_usdt
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            now_ms(),
            options.capital_usdt,
            options.noise_std_bps,
            options.seed,
            options.min_net_bps,
            len(trade_rows),
            total_pnl,
        ),
    )
    run_id = int(cur.lastrowid)

    for row, noise_bps, realized_bps, pnl in trade_rows:
        conn.execute(
            """
            INSERT INTO sim_trades (
                run_id, opportunity_id, exchange, symbol, observed_ts_ms,
                base_net_bps, noise_bps, realized_bps, pnl_usdt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                row["id"],
                row["exchange"],
                row["symbol"],
                row["observed_ts_ms"],
                row["net_bps"],
                noise_bps,
                realized_bps,
                pnl,
            ),
        )
    conn.commit()
    conn.close()
    avg = total_bps / len(trade_rows) if trade_rows else 0.0
    return SimSummary(run_id=run_id, trade_count=len(trade_rows), total_pnl_usdt=total_pnl, avg_realized_bps=avg)
