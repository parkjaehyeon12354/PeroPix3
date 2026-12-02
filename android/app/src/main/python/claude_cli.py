"""Claude Code CLI 를 안드로이드에서 — 데스크톱의 「AI 조수 ▸ CLI」를 그대로 쓰게 한다.

★실행: 공식 linux-arm64-musl 실행 파일(Bun)을 Alpine 의 musl 로더(`libldmusl.so`, APK 네이티브 폴더)로 띄운다.
  앱은 자기 데이터 폴더의 파일을 **exec** 하지 못하지만(W^X), 네이티브 폴더의 로더를 exec 하고 로더가 데이터
  폴더의 실행 파일을 **매핑**하는 것은 된다 (탭 실측 2026-12-03, targetSdk 36). 그래서 `claude …` 를 띄우는
  자리를 `libldmusl.so <실행 파일> …` 로 바꾼다 (`_Popen`).
★실행 파일은 둘 중 하나다: APK 에 실은 `libclaude.so`(개인용 빌드, `claude.dir`) 또는 **앱이 받은 것**.
  Claude Code 는 Anthropic 독점이라 공개 배포판에는 싣지 않고, 쓰는 사람이 「받기」를 누르면 Anthropic 의 공식
  npm 패키지(`@anthropic-ai/claude-code-linux-arm64-musl`)를 기기에서 직접 받는다 (`/api/android/claude/install`).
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

CLAUDE = ""  # 실행 파일 — APK 의 libclaude.so 또는 받아 둔 것. 없으면 "" (아직 안 받았다)
LOADER = ""
HOME = ""
_ENV: dict[str, str] = {}
NPM = "https://registry.npmjs.org/@anthropic-ai/claude-code-linux-arm64-musl/latest"


def _fetched(home: str) -> str:
    """앱이 받아 두는 자리 — 내부 저장소(로그인과 같은 곳). 공용 저장소는 exec 매핑이 안 된다"""
    return os.path.join(home, "claude", "claude")


def setup(libdir: str, home: str) -> bool:
    """로더가 실려 있으면 켠다. 실행 파일은 APK 에 실린 것 → 받아 둔 것 순으로 찾고, 없으면 받기를 기다린다."""
    global CLAUDE, LOADER, HOME
    ld = os.path.join(libdir, "libldmusl.so")
    if not os.path.isfile(ld):
        return False
    LOADER, HOME = ld, home
    for c in (os.path.join(libdir, "libclaude.so"), _fetched(home)):
        if os.path.isfile(c):
            CLAUDE = c
            break
    tmp = os.path.join(home, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["HOME"] = home  # `cliagent.config_dir()` 가 보는 ~/.claude 가 CLI 의 것과 같아야 한다
    _ENV.update(
        HOME=home,
        TMPDIR=tmp,
        HTTPS_PROXY=connect_proxy.start(),  # 비밀번호가 든 주소 — 이 CLI 만 쓴다
        NO_PROXY="127.0.0.1,localhost",  # 우리 백엔드(MCP)는 바로
        SHELL="/system/bin/sh",
        DISABLE_AUTOUPDATER="1",  # 업데이트는 APK 또는 설정의 「새 판 받기」로 한다
        MCP_TOOL_TIMEOUT="1800000",  # 승인 카드는 사람을 기다린다 (stdio 때의 30분과 같게)
    )
    _Popen = subprocess.Popen

    class Popen(_Popen):
        def __init__(self, args, *a, **kw):
            if CLAUDE and isinstance(args, (list, tuple)) and args and args[0] == CLAUDE:
                args = [LOADER, *args]
                kw["env"] = {**(kw.get("env") or os.environ), **_ENV}
            super().__init__(args, *a, **kw)

    # ★asyncio 의 create_subprocess_exec 도 안에서 이것을 부른다 (`agentsession`)
    subprocess.Popen = Popen
    return True


def install(server, port: int) -> None:
    """`import server` 뒤, `server.main()` 앞에서 부른다. `port` 는 실제로 잡은 포트다."""
    if not LOADER:
        return
    import cliagent
    import mcp_stdio
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    cliagent.find = lambda bins: (CLAUDE or None) if "claude" in bins else None  # 받기 전에는 「설치 안 됨」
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
        if not CLAUDE:
            return JSONResponse({"detail": "먼저 Claude Code 를 받으세요"}, status_code=409)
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
        if not CLAUDE:
            return {"loggedIn": False, "email": "", "method": ""}
        r = subprocess.run([CLAUDE, "auth", "status", "--json"], capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        try:
            d = json.loads(r.stdout)
        except ValueError:
            d = {}
        return {"loggedIn": bool(d.get("loggedIn")), "email": d.get("email") or "",
                "method": d.get("authMethod") or ""}

    # ── 받기 — Anthropic 의 공식 npm 패키지를 기기에서 직접 받는다 (재배포가 아니다) ──
    dl: dict = {"busy": False, "done": 0, "total": 0, "error": ""}

    def info() -> dict:
        ver = os.path.join(os.path.dirname(_fetched(HOME)), "version")
        return {**dl, "installed": bool(CLAUDE), "bundled": CLAUDE.endswith("libclaude.so"),
                "version": open(ver, encoding="utf-8").read().strip() if os.path.isfile(ver) else ""}

    def fetch() -> None:
        global CLAUDE
        import base64
        import hashlib
        import tarfile

        import httpx

        dst = _fetched(HOME)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tgz = dst + ".tgz.part"
        try:
            with httpx.Client(timeout=httpx.Timeout(30.0, read=300.0), follow_redirects=True) as c:
                meta = c.get(NPM).raise_for_status().json()
                h = hashlib.sha512()
                with c.stream("GET", meta["dist"]["tarball"]) as r, open(tgz, "wb") as f:
                    r.raise_for_status()
                    dl["total"] = int(r.headers.get("content-length") or 0)
                    for chunk in r.iter_bytes(1 << 20):
                        f.write(chunk)
                        h.update(chunk)
                        dl["done"] += len(chunk)
            # ★npm 목록의 무결성 값과 대조한다 — 중간에 바뀐 파일은 띄우지 않는다
            if "sha512-" + base64.b64encode(h.digest()).decode() != meta["dist"]["integrity"]:
                raise ValueError("받은 파일이 npm 목록의 sha512 와 다릅니다")
            with tarfile.open(tgz, "r:gz") as t, open(dst + ".part", "wb") as out:
                src = t.extractfile("package/claude")  # 이 한 파일만 꺼낸다 (경로를 풀지 않는다)
                while b := src.read(1 << 22):
                    out.write(b)
            os.chmod(dst + ".part", 0o700)
            os.replace(dst + ".part", dst)
            with open(os.path.join(os.path.dirname(dst), "version"), "w", encoding="utf-8") as f:
                f.write(str(meta.get("version") or ""))
            CLAUDE = dst
        except Exception as e:  # noqa: BLE001 — 까닭은 화면에 그대로 보인다
            dl["error"] = f"{type(e).__name__}: {e}"
        finally:
            dl["busy"] = False
            for p in (tgz, dst + ".part"):
                if os.path.exists(p):
                    os.remove(p)

    @server.app.get("/api/android/claude/install")
    def install_status():
        return info()

    @server.app.post("/api/android/claude/install")
    def install_start():
        if not dl["busy"]:
            dl.update(busy=True, done=0, total=0, error="")
            threading.Thread(target=fetch, daemon=True).start()
        return info()
