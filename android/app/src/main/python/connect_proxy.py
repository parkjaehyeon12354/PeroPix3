"""기기 안의 HTTPS(CONNECT) 프록시 — Claude Code CLI 가 바깥으로 나가는 길.

★★왜: Claude Code 는 musl 로 지은 실행 파일이다. musl 은 이름 풀이를 `/etc/resolv.conf` 로 하는데 안드로이드에는
  그 파일이 없어, API 요청이 매번 5초 기다렸다 끊겼다 (탭 실측: api_retry · error "unknown").
  CLI 에 `HTTPS_PROXY` 로 이 프록시를 주면 CLI 는 IP(127.0.0.1)로만 붙고, 이름 풀이는 안드로이드의
  정상 리졸버를 쓰는 파이썬이 한다.
★★문단속 — 127.0.0.1 은 기기의 **다른 앱도** 두드릴 수 있다:
  - 실행마다 바뀌는 비밀번호(Proxy-Authorization)를 요구한다. CLI 만 `HTTPS_PROXY` 로 받는다.
    (없으면 앱별 방화벽에 막힌 앱이 우리 앱 이름으로 나갈 수 있다)
  - 443 만, 그리고 **공인 주소만** 연다 — 이름을 우리가 풀고 그 IP 로 바로 붙는다(풀고 나서 바뀌는 틈이 없다).
    루프백·사설망·링크로컬로 가는 통로가 되지 않게.
  - 호스트 허용 목록은 두지 않는다 — Claude Code 의 WebFetch 가 아무 주소나 받는다.
"""
from __future__ import annotations

import asyncio
import base64
import hmac
import ipaddress
import secrets
import socket
import threading

USER = "peropix"


async def _pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


def _public(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_global


def _handler(auth: str):
    async def handle(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        async def deny(status: bytes, extra: bytes = b"") -> None:
            w.write(b"HTTP/1.1 " + status + b"\r\n" + extra + b"Content-Length: 0\r\n\r\n")
            await w.drain()
            w.close()

        try:
            head = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 30)).decode("latin-1")
            first, *lines = head.split("\r\n")
            method, target, _ = first.split(" ", 2)
            given = next((v.strip() for k, _, v in (ln.partition(":") for ln in lines)
                          if k.strip().lower() == "proxy-authorization"), "")
            if not hmac.compare_digest(given, auth):
                return await deny(b"407 Proxy Authentication Required", b'Proxy-Authenticate: Basic realm="peropix"\r\n')
            host, port = target.rsplit(":", 1)
            if method != "CONNECT" or port != "443":
                return await deny(b"403 Forbidden")
            infos = await asyncio.get_running_loop().getaddrinfo(host.strip("[]"), 443, type=socket.SOCK_STREAM)
            ip = next((str(i[4][0]) for i in infos if _public(str(i[4][0]))), None)
            if ip is None:
                return await deny(b"403 Forbidden")
            ur, uw = await asyncio.wait_for(asyncio.open_connection(ip, 443), 30)
        except Exception:
            try:
                await deny(b"502 Bad Gateway")
            except Exception:
                pass
            return
        w.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await w.drain()
        await asyncio.gather(_pipe(r, uw), _pipe(ur, w))

    return handle


def start(port: int = 0) -> str:
    """제 스레드·제 루프에서 돈다. CLI 에 넘길 `HTTPS_PROXY` 주소(비밀번호 포함)를 돌려준다."""
    token = secrets.token_urlsafe(24)
    auth = "Basic " + base64.b64encode(f"{USER}:{token}".encode()).decode()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", port))
    s.listen(64)

    def run() -> None:
        async def main() -> None:
            server = await asyncio.start_server(_handler(auth), sock=s)
            async with server:
                await server.serve_forever()

        asyncio.run(main())

    threading.Thread(target=run, daemon=True, name="connect-proxy").start()
    return f"http://{USER}:{token}@127.0.0.1:{s.getsockname()[1]}"


if __name__ == "__main__":  # 자체 점검 — 비밀번호 없으면 407, 있으면 공인 주소만 통과
    url = start()
    port = int(url.rsplit(":", 1)[1])

    def connect(target: str, auth_url: str | None) -> str:
        c = socket.create_connection(("127.0.0.1", port))
        hdr = ""
        if auth_url:
            cred = auth_url.split("//", 1)[1].split("@", 1)[0]
            hdr = "Proxy-Authorization: Basic " + base64.b64encode(cred.encode()).decode() + "\r\n"
        c.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n{hdr}\r\n".encode())
        line = c.recv(200).split(b"\r\n", 1)[0].decode()
        c.close()
        return line

    assert "407" in connect("example.com:443", None)
    assert "407" in connect("example.com:443", "http://peropix:wrong@x")
    assert "403" in connect("127.0.0.1:443", url)
    assert "403" in connect("192.168.0.1:443", url)
    assert "403" in connect("example.com:80", url)
    assert "200" in connect("example.com:443", url)
    print("ALL OK")
