"""데스크톱이 OS 에 맡기던 자리를 안드로이드 것으로 — `backend/files.py` 의 두 함수를 갈아 끼운다.

★화면의 「폴더 열기」·「폴더 고르기」 13곳(작업 폴더·씬 폴더·그림·보관함·로그·검열 저장 자리·일괄 변환…)은
  전부 `files._open` 과 `files.pick_dir` 로 모인다. 그 둘만 바꾸면 화면은 손대지 않아도 된다.
  - `_open(p, select)`: 파일을 고른 채로 → 공유 시트 · 폴더 → 「파일」 앱의 PeroPix (`Host.java`)
  - `pick_dir(start)`: 폴더 고르기 대화창 (PeroPix 폴더 안). 취소면 None — 데스크톱과 같은 계약
"""
from pathlib import Path


def install(data_dir: str) -> None:
    import files
    from java import jclass

    host = jclass("com.peropix.app.Host")

    def _open(p: Path, select: bool) -> None:
        if select and p.is_file():
            host.share(str(p))
        else:
            host.openDir(str(p if p.is_dir() else p.parent))

    def pick_dir(start: str = "") -> str | None:
        got = host.pickDir(data_dir, start or "")
        return None if got is None else str(got)

    files._open = _open
    files.pick_dir = pick_dir
    _pip_from_apk()


def _pip_from_apk() -> None:
    """플러그인 설치의 `python -m pip install --target _lib -r requirements.txt` 자리 (`plugins.install`).
    앱 안에는 pip 도 컴파일러도 없다 — 대신 플러그인이 쓰는 것(duckdb 등)을 APK 에 실어 두고(`build.gradle`),
    요구하는 패키지가 **다 실려 있으면** 깐 셈 친다. 없는 것이 있으면 그 이름으로 실패를 돌려준다.
    ponytail: 이름만 본다 (판 조건 `>=1.0` 은 안 따진다) — 실린 판이 어긋나는 플러그인이 나오면 그때 `packaging` 으로."""
    import re
    import subprocess
    from importlib import metadata

    _run = subprocess.run

    def run(cmd, *a, **kw):
        if not (isinstance(cmd, list) and cmd[1:4] == ["-m", "pip", "install"] and "-r" in cmd):
            return _run(cmd, *a, **kw)
        req = Path(cmd[cmd.index("-r") + 1])
        have, miss = [], []
        for line in req.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line.split("#", 1)[0])
            if not m:
                continue
            try:
                have.append(f"{m[1]} {metadata.version(m[1])}")
            except metadata.PackageNotFoundError:
                miss.append(m[1])
        if "--target" in cmd:
            Path(cmd[cmd.index("--target") + 1]).mkdir(parents=True, exist_ok=True)
        log = "안드로이드: pip 대신 APK 에 실린 패키지를 쓴다\n" + "".join(f"  있음: {h}\n" for h in have)
        if miss:
            log += "".join(f"  없음: {x}\n" for x in miss) + "이 앱(APK)에 실려 있지 않아 설치할 수 없습니다\n"
        return subprocess.CompletedProcess(cmd, 1 if miss else 0, log.encode("utf-8"))

    subprocess.run = run
