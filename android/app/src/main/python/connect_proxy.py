"""기기 안의 HTTPS(CONNECT) 프록시 — Claude Code CLI 가 바깥으로 나가는 길.

★★왜: Claude Code 는 musl 로 지은 실행 파일이다. musl 은 이름 풀이를 `/etc/resolv.conf` 로 하는데 안드로이드에는
  그 파일이 없어, API 요청이 매번 5초 기다렸다 끊겼다 (탭 실측: api_retry · error "unknown").
  CLI 에 `HTTPS_PROXY` 로 이 프록시를 주면 CLI 는 IP(127.0.0.1)로만 붙고, 이름 풀이는 안드로이드의
  정상 리졸버를 쓰는 파이썬이 한다.
★443 만 연다 — 기기 안의 다른 포트(우리 백엔드 포함)로 가는 통로가 되지 않게.
"""
from __future__ import annotations

import asyncio
import socket
import threading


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


async def _handle(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 30)
        method, target, _ = head.split(b"\r\n", 1)[0].decode("latin-1").split(" ", 2)
        host, port = target.rsplit(":", 1)
        if method != "CONNECT" or port != "443":
            w.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            w.close()
            return
        ur, uw = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), 443), 30)
    except Exception:
        try:
            w.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            w.close()
        except Exception:
            pass
        return
    w.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
    await w.drain()
    await asyncio.gather(_pipe(r, uw), _pipe(ur, w))


def start(port: int = 0) -> int:
    """제 스레드·제 루프에서 돈다. 잡은 포트를 돌려준다 (0 이면 빈 포트)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", port))
    s.listen(64)

    def run() -> None:
        async def main() -> None:
            server = await asyncio.start_server(_handle, sock=s)
            async with server:
                await server.serve_forever()

        asyncio.run(main())

    threading.Thread(target=run, daemon=True, name="connect-proxy").start()
    return s.getsockname()[1]


if __name__ == "__main__":  # 데스크톱에서 시험: python connect_proxy.py 18080
    import sys
    import time

    print("proxy on", start(int(sys.argv[1]) if len(sys.argv) > 1 else 0), flush=True)
    while True:
        time.sleep(3600)
