"""Claude Code CLI 를 안드로이드에서 — 데스크톱의 「AI 조수 ▸ CLI」를 그대로 쓰게 한다.

★실행: 공식 linux-arm64-musl 실행 파일(Bun)을 `libclaude.so`, Alpine 의 musl 로더를 `libldmusl.so` 로
  APK 네이티브 폴더에 싣는다. 앱은 자기 데이터 폴더의 파일을 exec 하지 못하고(W^X), 네이티브 폴더의
  것만 된다. 그래서 `claude …` 를 띄우는 자리를 `libldmusl.so libclaude.so …` 로 바꾼다 (`_Popen`).
★네트워크: musl 은 `/etc/resolv.conf` 가 없어 이름을 못 푼다 → `HTTPS_PROXY` 로 기기 안 프록시 (`connect_proxy`).
★도구: 데스크톱은 `python mcp_stdio.py` 를 자식으로 띄우는데 안드로이드에는 python 실행 파일이 없다 →
  같은 `mcp_stdio.handle()` 을 백엔드의 `/mcp`(HTTP MCP)로 연다.
★로그인: `claude auth login` 을 띄워 주소를 화면에 넘기고(브라우저), 코드를 받으면 stdin 으로 넣는다.
★알려진 한계: 실행 파일이 로더 밑에서 돌아 `process.execPath` 가 로더를 가리킨다 — CLI 가 저 자신을 다시
  띄우는 기능은 안 될 수 있다. PeroPix 도구(MCP)는 상관없다.
"""
# ★`from __future__ import annotations` 를 쓰지 않는다 — `install()` 안에서 들여온 `Request` 를 FastAPI 가
#   주석 문자열로는 못 찾는다 (모듈 전역에서만 찾는다). 탭 실측: NameError 로 부팅이 멈췄다
import asyncio
import json
import os
import re
import subprocess
import threading

import connect_proxy

CLAUDE = ""
LOADER = ""
_ENV: dict[str, str] = {}


def setup(libdir: str, home: str) -> bool:
    """APK 에 CLI 가 실려 있으면 켠다. 없으면(그렇게 빌드했으면) 아무것도 안 한다."""
    global CLAUDE, LOADER
    c, ld = os.path.join(libdir, "libclaude.so"), os.path.join(libdir, "libldmusl.so")
    if not (os.path.isfile(c) and os.path.isfile(ld)):
        return False
    CLAUDE, LOADER = c, ld
    tmp = os.path.join(home, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["HOME"] = home  # `cliagent.config_dir()` 가 보는 ~/.claude 가 CLI 의 것과 같아야 한다
    _ENV.update(
        HOME=home,
        TMPDIR=tmp,
        HTTPS_PROXY=connect_proxy.start(),  # 비밀번호가 든 주소 — 이 CLI 만 쓴다
        NO_PROXY="127.0.0.1,localhost",  # 우리 백엔드(MCP)는 바로
        SHELL="/system/bin/sh",
        DISABLE_AUTOUPDATER="1",  # 업데이트는 APK 로 한다
        MCP_TOOL_TIMEOUT="1800000",  # 승인 카드는 사람을 기다린다 (stdio 때의 30분과 같게)
    )
    _Popen = subprocess.Popen

    class Popen(_Popen):
        def __init__(self, args, *a, **kw):
            if isinstance(args, (list, tuple)) and args and args[0] == CLAUDE:
                args = [LOADER, *args]
                kw["env"] = {**(kw.get("env") or os.environ), **_ENV}
            super().__init__(args, *a, **kw)

    # ★asyncio 의 create_subprocess_exec 도 안에서 이것을 부른다 (`agentsession`)
    subprocess.Popen = Popen
    return True


def install(server, port: int) -> None:
    """`import server` 뒤, `server.main()` 앞에서 부른다. `port` 는 실제로 잡은 포트다."""
    if not CLAUDE:
        return
    import cliagent
    import mcp_stdio
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    cliagent.find = lambda bins: CLAUDE if "claude" in bins else None
    cliagent.mcp_spec = lambda backend: {"type": "http", "url": backend + "/mcp"}

    # ── /mcp: mcp_stdio 의 판단을 그대로 쓰고, 내보내는 자리만 HTTP 응답으로 ──
    backend = f"http://127.0.0.1:{port}{server.KEY_PREFIX}"
    os.environ["PEROPIX_BACKEND"] = backend
    os.environ["PEROPIX_INSIDE"] = "1"  # 앱 안의 조수다 (`cliagent.mcp_spec` 의 ★★주)
    mcp_stdio.BASE = backend
    tl = threading.local()
    mcp_stdio.send = lambda msg: tl.out.append(msg)

    def run(msgs: list) -> list:
        tl.out = []
        for m in msgs:
            mcp_stdio.handle(m)
        return tl.out

    @server.app.post("/mcp")
    async def mcp_post(request: Request):
        body = await request.json()
        out = await asyncio.to_thread(run, body if isinstance(body, list) else [body])
        if not out:
            return Response(status_code=202)  # 알림에는 답이 없다
        return JSONResponse(out if isinstance(body, list) else out[0])

    @server.app.get("/mcp")
    async def mcp_get():
        return Response(status_code=405)  # 서버가 먼저 보내는 스트림은 안 연다

    # ── 로그인 ──
    state: dict = {"proc": None, "buf": ""}

    def read(p: subprocess.Popen) -> None:
        while chunk := os.read(p.stdout.fileno(), 4096):
            state["buf"] += chunk.decode("utf-8", "replace")

    @server.app.post("/api/android/claude/login")
    def login_start():
        p = state["proc"]
        if p and p.poll() is None:
            p.kill()
        state["buf"] = ""
        p = state["proc"] = subprocess.Popen(
            [CLAUDE, "auth", "login"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, bufsize=0,
        )
        threading.Thread(target=read, args=(p,), daemon=True).start()
        for _ in range(300):
            m = re.search(r"https://\S+", state["buf"])
            if m:
                return {"url": m.group(0)}
            if p.poll() is not None:
                break
            threading.Event().wait(0.1)
        return JSONResponse({"detail": state["buf"][-500:] or "로그인 주소를 받지 못했습니다"}, status_code=500)

    @server.app.post("/api/android/claude/code")
    def login_code(body: dict):
        p = state["proc"]
        if not p or p.poll() is not None:
            return {"done": True, "out": state["buf"][-500:]}
        p.stdin.write((str(body.get("code", "")).strip() + "\n").encode())
        p.stdin.flush()
        try:
            p.wait(60)
        except subprocess.TimeoutExpired:
            pass
        return {"done": p.poll() is not None, "out": state["buf"][-500:]}

    @server.app.get("/api/android/claude/status")
    def login_status():
        r = subprocess.run([CLAUDE, "auth", "status", "--json"], capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        try:
            d = json.loads(r.stdout)
        except ValueError:
            d = {}
        return {"loggedIn": bool(d.get("loggedIn")), "email": d.get("email") or "",
                "method": d.get("authMethod") or ""}
