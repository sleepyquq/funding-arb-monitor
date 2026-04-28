from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
from urllib.parse import unquote, urlparse


class WebSocketProtocolError(RuntimeError):
    pass


class SimpleWebSocket:
    def __init__(self, url: str, timeout: float = 10.0, proxy_url: str | None = None) -> None:
        self.url = url
        self.timeout = timeout
        self.proxy_url = proxy_url
        self.sock: socket.socket | None = None

    def connect(self) -> None:
        parsed = urlparse(self.url)
        if parsed.scheme not in {"ws", "wss"}:
            raise WebSocketProtocolError(f"不支持的 WebSocket scheme: {parsed.scheme}")
        host = parsed.hostname
        if not host:
            raise WebSocketProtocolError("WebSocket URL 缺少 host")
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        raw = self._create_tcp_tunnel(host, port)
        if parsed.scheme == "wss":
            ctx = ssl.create_default_context()
            raw = ctx.wrap_socket(raw, server_hostname=host)
        raw.settimeout(self.timeout)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        headers = [
            f"GET {path} HTTP/1.1",
            f"Host: {host}:{port}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
            "User-Agent: funding-arb-monitor/0.1 readonly-market-data",
            "",
            "",
        ]
        raw.sendall("\r\n".join(headers).encode("ascii"))
        response = self._read_http_header(raw)
        if " 101 " not in response.split("\r\n", 1)[0]:
            raise WebSocketProtocolError(f"WebSocket 握手失败: {response.splitlines()[0]}")
        expected = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if expected.lower() not in response.lower():
            raise WebSocketProtocolError("WebSocket 握手校验失败")
        self.sock = raw

    def _create_tcp_tunnel(self, host: str, port: int) -> socket.socket:
        if not self.proxy_url:
            return socket.create_connection((host, port), timeout=self.timeout)

        proxy = urlparse(self.proxy_url)
        if proxy.scheme not in {"http", "https"}:
            raise WebSocketProtocolError("WebSocket 代理目前只支持 http/https 代理")
        proxy_host = proxy.hostname
        if not proxy_host:
            raise WebSocketProtocolError("代理 URL 缺少 host")
        proxy_port = proxy.port or (443 if proxy.scheme == "https" else 80)
        raw = socket.create_connection((proxy_host, proxy_port), timeout=self.timeout)
        if proxy.scheme == "https":
            ctx = ssl.create_default_context()
            raw = ctx.wrap_socket(raw, server_hostname=proxy_host)
        raw.settimeout(self.timeout)
        self._send_connect_request(raw, host, port, proxy)
        return raw

    def _send_connect_request(self, sock: socket.socket, host: str, port: int, proxy) -> None:
        target = f"{host}:{port}"
        headers = [
            f"CONNECT {target} HTTP/1.1",
            f"Host: {target}",
            "Proxy-Connection: Keep-Alive",
            "User-Agent: funding-arb-monitor/0.1 readonly-market-data",
        ]
        if proxy.username:
            username = unquote(proxy.username)
            password = unquote(proxy.password or "")
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            headers.append(f"Proxy-Authorization: Basic {token}")
        headers.extend(["", ""])
        sock.sendall("\r\n".join(headers).encode("ascii"))
        response = self._read_http_header(sock)
        status = response.split("\r\n", 1)[0]
        if " 200 " not in status:
            raise WebSocketProtocolError(f"代理 CONNECT 失败: {status}")

    def _read_http_header(self, sock: socket.socket) -> str:
        chunks: list[bytes] = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\r\n\r\n" in b"".join(chunks):
                break
        return b"".join(chunks).decode("iso-8859-1", errors="replace")

    def send_json(self, payload: object) -> None:
        self.send_text(json.dumps(payload, separators=(",", ":")))

    def send_text(self, payload: str) -> None:
        self._send_frame(payload.encode("utf-8"), opcode=0x1)

    def recv_json(self) -> object:
        text = self.recv_text()
        return json.loads(text)

    def recv_text(self) -> str:
        while True:
            opcode, payload = self._recv_frame()
            if opcode == 0x1:
                return payload.decode("utf-8")
            if opcode == 0x8:
                raise WebSocketProtocolError("WebSocket 被远端关闭")
            if opcode == 0x9:
                self._send_frame(payload, opcode=0xA)
                continue
            if opcode == 0xA:
                continue

    def _send_frame(self, payload: bytes, opcode: int) -> None:
        if self.sock is None:
            raise WebSocketProtocolError("WebSocket 尚未连接")
        first = 0x80 | opcode
        mask_bit = 0x80
        length = len(payload)
        if length < 126:
            header = struct.pack("!BB", first, mask_bit | length)
        elif length < (1 << 16):
            header = struct.pack("!BBH", first, mask_bit | 126, length)
        else:
            header = struct.pack("!BBQ", first, mask_bit | 127, length)
        mask = os.urandom(4)
        masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def _recv_exact(self, size: int) -> bytes:
        if self.sock is None:
            raise WebSocketProtocolError("WebSocket 尚未连接")
        chunks: list[bytes] = []
        remaining = size
        while remaining:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise WebSocketProtocolError("WebSocket 读取中断")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _recv_frame(self) -> tuple[int, bytes]:
        first, second = struct.unpack("!BB", self._recv_exact(2))
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else b""
        payload = self._recv_exact(length) if length else b""
        if masked:
            payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        return opcode, payload

    def close(self) -> None:
        if self.sock is not None:
            try:
                self._send_frame(b"", opcode=0x8)
            except OSError:
                pass
            try:
                self.sock.close()
            finally:
                self.sock = None
