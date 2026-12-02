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
