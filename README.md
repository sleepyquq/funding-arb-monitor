# funding-arb-monitor

`funding-arb-monitor` is a **read-only funding-rate arbitrage research and risk-filtering tool**.

It studies whether large-cap crypto spot + USDT perpetual setups can realistically cover basis, funding, fees, slippage, liquidity depth, and real-world execution noise before any live trading work is considered.

## Current Positioning

This project is **not** a live trading bot.

After diagnostics on the collected data, live trading development is paused. The project is now positioned as:

```text
Funding-rate arbitrage research tool / risk filter
```

Current goals:

- Collect public market data for one to two weeks or longer.
- Analyze spot/perpetual basis and funding-rate distributions.
- Simulate conservative paper results from historical snapshots.
- Filter out ideas that cannot cover fees, slippage, depth, and noise.
- Keep all live execution work out of scope.

Latest diagnostic report:

```text
docs/diagnostic_report_2026-04-28.md
```

Current conclusion: existing samples contain no positive net-yield opportunity under the conservative cost model, and the cost-model checks found no formula or unit error.

## Safety Boundary

The current version only reads public market data.

- No exchange API keys are required.
- No private credentials are read.
- No account queries are implemented.
- No live execution module is implemented.
- No account transfers are implemented.
- All "opportunities" and "trades" are monitoring or simulation records only.

After every code change, run:

```powershell
python -m funding_arb_monitor safety-scan
```

If the safety scan fails, fix it before collecting data again.

## Default Monitoring Scope

- Exchanges: Binance, OKX
- Symbols: BTC, ETH, SOL, BNB, XRP
- Setup: same-exchange spot + USDT perpetual
- Executable direction: buy spot + short perpetual only when funding is positive
- Negative funding: recorded for research, not treated as executable
- Storage: SQLite
- Default database path: `data\funding_arb_monitor.sqlite3`
- Daily report command: `python -m funding_arb_monitor daily-report`

## Requirements

- Windows PowerShell
- Python 3.11 or newer
- No third-party Python package is required

Enter the project directory:

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
```

Check Python:

```powershell
python --version
```

## First Run Checklist

Run these commands in order.

### 1. Run Tests

```powershell
python -m unittest discover
```

Expected result:

```text
OK
```

### 2. Run Safety Scan

```powershell
python -m funding_arb_monitor safety-scan
```

Expected result:

```text
安全扫描通过：未发现真实交易高风险调用名。
```

### 3. Run Connectivity Diagnostics

```powershell
python -m funding_arb_monitor doctor
```

`doctor` checks:

- SQLite write access
- Binance / OKX DNS resolution
- Binance / OKX public REST APIs
- Binance / OKX WebSocket handshakes

Start long-running collection only after the important checks pass.

If you do not want to enable TUN mode, use a local HTTP proxy. For example, if your proxy listens on port `7897`:

```powershell
python -m funding_arb_monitor doctor --proxy http://127.0.0.1:7897
```

`--proxy` is used for both REST and WebSocket connections. WebSocket connections use an HTTP CONNECT tunnel.

### 4. Run a 10-Minute Trial Collection

```powershell
python -m funding_arb_monitor collect --duration-seconds 600
```

The collector will:

- Prefer WebSocket BBO data.
- Use REST as a fallback.
- Refresh funding rates periodically.
- Compute opportunity snapshots at a fixed interval.
- Write data to SQLite.

Run collection through a local proxy:

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

### 5. Inspect Opportunities

```powershell
python -m funding_arb_monitor opportunities
```

Output columns:

- `net_bps`: basis + funding - fees - slippage buffer
- `funding_bps`: current funding rate in bps
- `basis_bps`: perpetual bid versus spot ask
- `executable`: whether the conservative filter passed
- `reason`: why the snapshot passed or failed

`executable = yes` only means the research filter passed. It does not trigger any live action.

### 6. Generate a Daily Report

```powershell
python -m funding_arb_monitor daily-report
```

The daily report includes:

- Number of scans today
- Positive funding count
- Non-positive funding count
- Open-condition count
- Fee-filtered count
- Volatility/slippage-filtered count
- Highest funding rate
- Average funding rate

Report a specific date:

```powershell
python -m funding_arb_monitor daily-report --date 2026-04-28
```

Use a different net threshold:

```powershell
python -m funding_arb_monitor daily-report --min-net-bps 2
```

Reporting definitions:

- Scan count comes from `opportunity_snapshots`.
- Fee-filtered means positive-funding samples failed after fee deduction.
- Volatility-filtered means samples passed after fees but failed after the slippage/noise buffer.

### 7. Run Conservative Simulation

```powershell
python -m funding_arb_monitor simulate
```

Default simulation parameters:

- Capital: `1000 USDT`
- Gaussian noise standard deviation: `3 bps`
- Random seed: `42`
- Only executable historical snapshots are used

Custom example:

```powershell
python -m funding_arb_monitor simulate --capital-usdt 1000 --noise-std-bps 5 --seed 123
```

## Common Commands

### Help

```powershell
python -m funding_arb_monitor --help
python -m funding_arb_monitor collect --help
python -m funding_arb_monitor simulate --help
python -m funding_arb_monitor daily-report --help
```

### Custom Database Path

```powershell
python -m funding_arb_monitor --db data\test.sqlite3 doctor
python -m funding_arb_monitor --db data\test.sqlite3 doctor --proxy http://127.0.0.1:7897
python -m funding_arb_monitor --db data\test.sqlite3 collect --duration-seconds 600
python -m funding_arb_monitor --db data\test.sqlite3 collect --proxy http://127.0.0.1:7897
python -m funding_arb_monitor --db data\test.sqlite3 opportunities
python -m funding_arb_monitor --db data\test.sqlite3 daily-report
python -m funding_arb_monitor --db data\test.sqlite3 simulate
```

### Custom Symbols

```powershell
python -m funding_arb_monitor collect --symbols BTC,ETH,SOL
```

### REST-Only Mode

If WebSocket is unstable, run REST-only mode:

```powershell
python -m funding_arb_monitor collect --duration-seconds 600 --no-websocket
```

If you do not want TUN mode but still want WebSocket data, prefer:

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

### Collection Intervals

```powershell
python -m funding_arb_monitor collect --interval-seconds 5 --funding-interval-seconds 60 --snapshot-interval-seconds 5
```

Parameters:

- `--interval-seconds`: REST fallback polling interval
- `--funding-interval-seconds`: funding-rate refresh interval
- `--snapshot-interval-seconds`: opportunity snapshot interval; this affects opportunity statistics, not WebSocket tick storage

### Batch Write Throughput

```powershell
python -m funding_arb_monitor collect --max-drain-items 10000
```

`--max-drain-items` controls how many queued WebSocket ticks are drained and batch-written to SQLite in one main-loop pass.

If memory keeps growing, SQLite writes may still be slower than WebSocket input. Try:

```powershell
python -m funding_arb_monitor collect --max-drain-items 20000
```

This does not intentionally drop market ticks; it only raises the batch-write limit.

### Opportunity Model Parameters

```powershell
python -m funding_arb_monitor collect --notional-usdt 1000 --slippage-bps 8 --min-net-bps 0
```

Parameters:

- `--notional-usdt`: notional size used for opportunity checks
- `--slippage-bps`: conservative slippage/noise buffer
- `--min-net-bps`: minimum net-yield threshold

## Long-Running Collection

After diagnostics pass, start continuous collection:

```powershell
python -m funding_arb_monitor collect
```

Without `--duration-seconds`, the collector runs until you stop it.

For proxy-based collection:

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897 --max-drain-items 20000 --snapshot-interval-seconds 5
```

Suggested first-stage collection length: one to two weeks or longer.

In another PowerShell window, inspect opportunities:

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
python -m funding_arb_monitor opportunities
```

When updating the program, stop the old collector process and restart it. As long as the same database path is used, new data will be appended to the existing SQLite database. Realtime data during downtime is not backfilled.

Do not run two collectors writing to the same SQLite database at the same time.

## SQLite Tables

Default database:

```text
data\funding_arb_monitor.sqlite3
```

Main tables:

- `market_ticks`: spot and perpetual BBO ticks
- `funding_rates`: funding rate, next funding time, mark/index data
- `instrument_specs`: exchange instrument metadata, especially OKX contract values
- `opportunity_snapshots`: opportunity calculations
- `sim_runs`: simulation run summaries
- `sim_trades`: simulated trade rows

## Net-Yield Formula

The current model is intentionally conservative:

```text
net_bps = basis_bps + funding_bps - fee_bps - slippage_bps
```

Definitions:

- `basis_bps = (perp_bid - spot_ask) / spot_ask * 10000`
- `funding_bps = funding_rate * 10000`
- `fee_bps = (spot_taker + perp_taker) * 2 * 10000`
- `slippage_bps = 8` by default

The model assumes:

- Spot entry uses ask price.
- Perpetual short entry uses bid price.
- Both spot and perpetual are estimated as taker fills.
- Fees are conservatively estimated for entry and exit.
- A slippage/noise buffer is deducted.

This may underestimate idealized yield, but it is more suitable for filtering ideas before any live work.

## Known Limits

This is a research system, not a production trading system.

- It collects BBO data, not full order books.
- It does not handle balances, margin, liquidation risk, or account operations.
- It does not model borrowing spot assets.
- It does not implement cross-exchange execution.
- It does not implement live account risk controls.
- Simulation is based on historical opportunity snapshots and does not guarantee fillability.

These limits are intentional. The project should remain a research and risk-filtering tool until the data supports further work.

## Network Troubleshooting

If `doctor` reports errors such as:

```text
getaddrinfo failed
WinError 10106
timed out
SSL EOF
```

Check the following:

1. Can your browser open Binance / OKX?
2. Can PowerShell resolve domains?

```powershell
Resolve-DnsName www.okx.com
Resolve-DnsName api.binance.com
```

3. Can PowerShell access public APIs?

```powershell
curl.exe "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"
curl.exe "https://api.binance.com/api/v3/ticker/bookTicker?symbol=BTCUSDT"
```

4. If using a local HTTP proxy:

```powershell
curl.exe -x http://127.0.0.1:7897 "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"
python -m funding_arb_monitor doctor --proxy http://127.0.0.1:7897
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

5. Check VPN, firewall, antivirus, and local proxy settings.

If Winsock is broken, an administrator PowerShell may run:

```powershell
netsh winsock reset
```

Restart Windows after running it.

## Git Version Management

The project is a Git repository.

Check status:

```powershell
git status
```

Commit changes:

```powershell
git add .
git commit -m "Describe current change"
```

View history:

```powershell
git log --oneline
```

Initial baseline commit:

```text
f9ac014 Initial read-only arbitrage monitor
```

The latest diagnostic-positioning commit:

```text
4a0d2ff Document research positioning after diagnostics
```

Be careful with destructive rollback commands. Check whether local work should be preserved before using them.

## Recommended Daily Workflow

Start each session:

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
git status
python -m unittest discover
python -m funding_arb_monitor safety-scan
python -m funding_arb_monitor doctor --proxy http://127.0.0.1:7897
```

Start collection:

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897 --max-drain-items 20000 --snapshot-interval-seconds 5
```

Inspect opportunities:

```powershell
python -m funding_arb_monitor opportunities
```

Generate a daily report:

```powershell
python -m funding_arb_monitor daily-report
```

Run simulation:

```powershell
python -m funding_arb_monitor simulate
```

Commit a completed change:

```powershell
git add .
git commit -m "Describe current change"
```
