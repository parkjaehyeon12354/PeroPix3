"""안드로이드 입구 — Chaquopy 가 자바 스레드에서 부른다 (`MainActivity` / `BackendService`).

★백엔드는 데스크톱과 **같은 파일**을 쓴다. 자바가 APK 자산의 `inner/`(backend·public·shared·models·plug-app)를
  `files/inner` 로 풀어 두고, 여기서 그 `backend/` 를 sys.path 에 올려 `server.main()` 을 그대로 돌린다.
  데이터는 맥 배포판과 같은 길(`PEROPIX_DATA_DIR`)로 앱 밖에 둔다.
"""
from __future__ import annotations

import os
import socket
import sys

_ARGS: list[str] = []
_SOCK: socket.socket | None = None


def bind_port(want: int = 8770) -> socket.socket:
    """★포트는 **되도록 고정**한다 — 웹뷰의 localStorage·IndexedDB 는 오리진(포트 포함)마다 따로라,
    켤 때마다 바뀌면 화면 설정이 매번 날아간다. 막혀 있을 때만 빈 포트로 간다.
    ★★잡은 소켓을 **놓지 않고** uvicorn 에 그대로 넘긴다 (`serve`). 골라 두고 놓으면 무거운 import 가 도는
      몇 초 사이에 다른 앱이 그 포트를 채 가 백엔드 행세를 할 수 있다 — 화면이 토큰을 그쪽으로 보낸다."""
    for p in (want, 0):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # ★리눅스는 앞 실행의 연결이 TIME_WAIT 로 남아 있으면 같은 포트를 안 준다 — 강제 종료 뒤 다시 켜면
        #   늘 그랬다 (탭 실측: 8770 대신 37283). SO_REUSEADDR 는 그것만 풀고, 남이 **듣고 있는** 포트는 여전히 막는다
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", p))
            # ★바로 듣는다 — 묶기만 한 소켓은 SO_REUSEADDR 를 켠 다른 앱이 같은 포트에 함께 묶을 수 있다.
            #   듣는 소켓이 있으면 아무도 못 묶는다. import 동안 온 연결은 대기열에 있다가 uvicorn 이 받는다
            s.listen(128)
            return s
        except OSError:
            s.close()
    raise OSError("포트를 잡지 못했습니다")


class _Tee:
    """stdout 을 logcat(Chaquopy) 과 `logs/peropix.log` 양쪽에 — 데스크톱은 껍데기가 하던 일이다."""

    def __init__(self, a, b):
        self.a, self.b = a, b

    def write(self, s):
        self.a.write(s)
        try:
            self.b.write(s)
            self.b.flush()
        except Exception:
            pass
        return len(s)

    def flush(self):
        self.a.flush()

    def __getattr__(self, name):
        return getattr(self.a, name)


def prepare(inner: str, data: str, key: str, libdir: str, home: str) -> int:
    """환경을 깔고 쓸 포트를 돌려준다 (빠르다). 무거운 import 는 `serve()` 에서.
    `libdir` = APK 네이티브 폴더(실행 가능한 유일한 자리), `home` = 앱 내부 저장소(CLI 로그인이 사는 곳)."""
    os.environ["PEROPIX_KEY"] = key
    os.environ["PEROPIX_DATA_DIR"] = data
    # ★로컬 LLM(OpenAI 호환 서버) 공급자를 연다 (`llm.LOCAL_READY`). 데스크톱 배포판은 닫혀 있다.
    #   탭에서는 PC 의 LM Studio·llama-server 를 같은 와이파이 주소로, 또는 기기 안 서버를 127.0.0.1 로 부른다
    os.environ["PEROPIX_LOCAL_LLM"] = "1"
    os.environ["PYTHONUTF8"] = "1"
    backend = os.path.join(inner, "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)

    logs = os.path.join(data, "logs")
    os.makedirs(logs, exist_ok=True)
    log = os.path.join(logs, "peropix.log")
    if os.path.exists(log):
        os.replace(log, os.path.join(logs, "peropix.prev.log"))
    f = open(log, "w", encoding="utf-8")
    sys.stdout = _Tee(sys.stdout, f)
    sys.stderr = _Tee(sys.stderr, f)

    global _SOCK
    _SOCK = bind_port()
    port = _SOCK.getsockname()[1]
    _ARGS[:] = ["server.py", "--port", str(port)]

    # ★Claude Code CLI 가 APK 에 실려 있으면 켠다 (`claude_cli.py`). 서버를 읽기 전에 — 실행 자리를 바꿔 끼운다
    import claude_cli

    claude_cli.setup(libdir, home)
    return port


def serve() -> None:
    """서버를 띄우고 **돌아오지 않는다**."""
    # ponytail: pydantic-core(Rust) 는 안드로이드 휠이 없어 pydantic v1 로 돈다. backend/ 가 v2 에서 쓰는
    #   것은 `model_dump()`·`model_copy(update=)` 둘뿐이라 v1 의 같은 것으로 잇는다 (둘 다 update 를 검증 안 함).
    #   v2 API 를 더 쓰게 되면 여기에 더한다 — `grep -n "\.model_" backend/*.py` 로 확인한다.
    from pydantic import BaseModel

    if not hasattr(BaseModel, "model_dump"):
        BaseModel.model_dump = BaseModel.dict
        BaseModel.model_copy = BaseModel.copy

    # ★Chaquopy 의 Pillow 에는 WebP 가 없다 — 안드로이드 코덱으로 잇는다 (`pil_webp.py`)
    import pil_webp

    pil_webp.install_android()

    # ★`server.main()` 은 `uvicorn.run(app, host=, port=)` 로 스스로 잡으려 한다 — 이미 잡아 둔 소켓으로 돌린다
    import uvicorn

    def run_on_held_socket(app, **kw):
        kw.pop("host", None)
        kw.pop("port", None)
        uvicorn.Server(uvicorn.Config(app, **kw)).run(sockets=[_SOCK])

    uvicorn.run = run_on_held_socket

    sys.argv = list(_ARGS)
    import server
    import claude_cli
    import android_host

    claude_cli.install(server, _SOCK.getsockname()[1])
    android_host.install(os.environ["PEROPIX_DATA_DIR"])  # 탐색기·폴더 찾기 창 자리
    server.main()
