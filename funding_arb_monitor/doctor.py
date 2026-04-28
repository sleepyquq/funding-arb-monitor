from __future__ import annotations

from pathlib import Path

from .db import connect, init_db
from .models import CheckResult
from .net import check_dns, configure_proxy_env, http_json
from .ws_client import SimpleWebSocket


DNS_HOSTS = (
    "api.binance.com",
    "fapi.binance.com",
    "stream.binance.com",
    "fstream.binance.com",
    "www.okx.com",
    "ws.okx.com",
)

HTTP_ENDPOINTS = (
    ("Binance 现货公开行情", "https://api.binance.com/api/v3/ticker/bookTicker?symbol=BTCUSDT"),
    ("Binance 永续资金费率", "https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT"),
    ("OKX 现货公开行情", "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"),
    ("OKX 永续资金费率", "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP"),
)

WS_ENDPOINTS = (
    ("Binance 现货 WebSocket", "wss://stream.binance.com:9443/ws/btcusdt@bookTicker"),
    ("Binance 永续 WebSocket", "wss://fstream.binance.com/ws/btcusdt@bookTicker"),
    ("OKX 公共 WebSocket", "wss://ws.okx.com:8443/ws/v5/public"),
)


def run_doctor(
    db_path: str,
    timeout: float = 10.0,
    proxy_url: str | None = None,
) -> list[CheckResult]:
    configure_proxy_env(proxy_url)
    results: list[CheckResult] = []
    results.append(_check_sqlite(db_path))
    for host in DNS_HOSTS:
        results.append(_check_dns_host(host, timeout))
    for name, url in HTTP_ENDPOINTS:
        results.append(_check_http(name, url, timeout))
    for name, url in WS_ENDPOINTS:
        results.append(_check_ws(name, url, timeout, proxy_url))
    print_doctor_results(results)
    return results


def _check_sqlite(db_path: str) -> CheckResult:
    try:
        path = Path(db_path)
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        conn = connect(path)
        init_db(conn)
        conn.close()
        return CheckResult("SQLite 写入权限", True, f"可写入 {path}")
    except Exception as exc:
        return CheckResult("SQLite 写入权限", False, str(exc))


def _check_dns_host(host: str, timeout: float) -> CheckResult:
    try:
        ips = check_dns(host, timeout=timeout)
        return CheckResult(f"DNS {host}", True, ips)
    except Exception as exc:
        return CheckResult(f"DNS {host}", False, str(exc))


def _check_http(name: str, url: str, timeout: float) -> CheckResult:
    try:
        payload = http_json(url, timeout=timeout)
        text = str(payload)
        return CheckResult(name, True, text[:180])
    except Exception as exc:
        return CheckResult(name, False, str(exc))


def _check_ws(name: str, url: str, timeout: float, proxy_url: str | None = None) -> CheckResult:
    ws = SimpleWebSocket(url, timeout=timeout, proxy_url=proxy_url)
    try:
        ws.connect()
        if "OKX" in name:
            ws.send_json({"op": "subscribe", "args": [{"channel": "tickers", "instId": "BTC-USDT"}]})
        return CheckResult(name, True, "握手成功")
    except Exception as exc:
        return CheckResult(name, False, str(exc))
    finally:
        ws.close()


def print_doctor_results(results: list[CheckResult]) -> None:
    print("网络与运行环境诊断：")
    for item in results:
        status = "[OK]" if item.ok else "[失败]"
        print(f"{status} {item.name}: {item.detail}")
    if any(not item.ok for item in results):
        print("\n存在失败项。请优先检查本机 DNS、代理、网络权限或交易所 API 可达性。")
    else:
        print("\n所有诊断项通过，可以启动只读采集。")
