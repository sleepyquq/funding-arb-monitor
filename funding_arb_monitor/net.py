from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request


USER_AGENT = "funding-arb-monitor/0.1 readonly-market-data"


class NetworkError(RuntimeError):
    pass


def configure_proxy_env(proxy_url: str | None) -> None:
    if not proxy_url:
        return
    os.environ["HTTP_PROXY"] = proxy_url
    os.environ["HTTPS_PROXY"] = proxy_url
    os.environ["ALL_PROXY"] = proxy_url
    os.environ.setdefault("NO_PROXY", "localhost,127.0.0.1,::1")


def http_json(url: str, timeout: float = 10.0) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:300]
        raise NetworkError(f"HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        raise NetworkError(str(exc)) from exc
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise NetworkError(f"响应不是 JSON: {payload[:200]}") from exc


def check_dns(host: str, timeout: float = 5.0) -> str:
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        infos = socket.getaddrinfo(host, None)
    finally:
        socket.setdefaulttimeout(old_timeout)
    ips = sorted({item[4][0] for item in infos})
    return ", ".join(ips[:4]) if ips else "未返回 IP"
