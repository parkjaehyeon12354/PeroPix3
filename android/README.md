# PeroPix for Android (갤럭시 탭)

데스크톱 PeroPix 를 **태블릿 단독으로** 돌리는 APK. PC 가 필요 없다 — 그림은 원래도 NovelAI 가 만든다.

## 어떻게 도나

| 데스크톱 | 안드로이드 |
|---|---|
| Tauri 창 (`src-tauri/`) | `MainActivity` 의 WebView |
| 임베드 파이썬 + `backend/server.py` | Chaquopy 파이썬 3.13 + **같은** `backend/` (`python/android_main.py` 가 띄운다) |
| `onnxruntime` (검열·태거) | 자바 onnxruntime-android (`OrtBridge.java` + `python/onnxruntime/` 대역) |
| pydantic v2 | pydantic v2 — pydantic-core 는 안드로이드 휠이 없어 직접 지은 휠 (`build-pydantic-core.ps1` → `app/wheels/`) |
| 플러그인 `requirements.txt` → pip | APK 에 실어 둔 패키지로 갈음 (`python/android_host.py` 의 `_pip_from_apk`). 지금 실린 것: duckdb (태그 굴리기, 직접 지은 휠 `build-duckdb.ps1`) |
| Pillow 의 WebP (libwebp) | 안드로이드 코덱 (`WebpBridge.java` + `python/pil_webp.py`, 점검: `check_pil_webp.py`) |
| 실행 파일 옆 폴더 | 앱 전용 폴더 `Android/data/com.peropix.app/files` |

- 화면 파일(`dist/`)은 웹뷰가 APK 자산에서 바로 읽고, `/k/<열쇠>/…` 만 기기 안 백엔드(127.0.0.1)로 간다.
- 앱을 내려도 포그라운드 서비스가 백엔드를 붙든다 → 큐가 계속 돈다. 완전히 끄려면 알림의 **종료**.
- 두 손가락 핀치 = Ctrl+휠 (캔버스·편집기·검열 확대).
- 화면 폭이 1000dp 보다 좁으면(세로·분할 화면) 1000 폭으로 그려 줄인다.
- 앱에서 **갤러리에 골라 둔 그림**은 앱을 떠날 때 사본이 `사진/PeroPix` 로 나가 기기 갤러리에 뜬다.
- ★데이터를 공용 저장소에 두지 않는다 — 토큰(`data/secrets.json`)과 백엔드가 실행하는 플러그인(`plugins/`)이
  거기 있어, 다른 앱이 읽거나 코드를 심을 수 있다. 백업은 PC 에 USB 로 꽂아 위 폴더를 복사한다.
  **앱을 지우면 함께 지워진다** (지울 때 「데이터 남기기」를 고르면 남는다).

## 빌드

```powershell
.\android\build.ps1
```

필요한 것: JDK 17, Android SDK(platform 36), Python 3.13(`py -3.13` — Chaquopy 가 pip 를 돌린다), Node.
경로 기본값은 `E:\android-dev` (`build.ps1` 머리). 서명 열쇠는 `android/keystore.properties` +
`android/peropix-release.jks` (깃에 안 올라간다 — **잃으면 같은 앱 위로 업데이트 설치가 안 되니 백업**).
없으면 디버그 열쇠로 서명된다.

## Claude Code CLI 조수

Claude Code 는 Anthropic 독점이라 **APK 에 싣지 않는다** (아래 「라이선스와 배포 고지」). 쓰는 사람이 기기에서 직접 받는다.

1. 설정 ▸ AI 조수 ▸ 로컬 CLI ▸ **받기** — Anthropic 의 공식 npm 패키지 `@anthropic-ai/claude-code-linux-arm64-musl` 을
   받아 npm 목록의 sha512 와 대조하고 앱 내부 저장소(`files/home/claude/`)에 둔다 (탭 실측 2026-12-03: 182MB · 25초, 설치 뒤 388MB).
2. 같은 자리의 **로그인** 으로 기기 안에서 로그인한다 (`claude auth login` · 브라우저 · 코드).
3. 앱은 CLI 를 스스로 업데이트하지 않는다 — **새 판 받기** 로 바꾼다.

개인용으로 APK 에 싣고 싶으면 `fetch-claude.ps1` 로 받아 두고 `local.properties` 에 `claude.dir=…` 를 적는다
(APK +150MB). 실린 것이 있으면 그것을 먼저 쓴다. **이렇게 지은 APK 는 남에게 주지 않는다.**

| 막힌 것 | 푼 방법 (`python/claude_cli.py`) |
|---|---|
| npm 판도 이제 네이티브(Bun) 실행 파일뿐이고 musl·glibc 용이다 | Alpine 의 musl 로더(`libldmusl.so`)로 띄운다 |
| 앱은 제 데이터 폴더의 파일을 exec 못 한다 (W^X) | 로더만 APK 네이티브 폴더에 싣고(`android/musl/`, `useLegacyPackaging`) 받은 실행 파일은 로더에게 넘긴다 — 로더가 데이터 폴더의 파일을 **매핑**하는 것은 된다 (탭 실측, targetSdk 36) |
| musl 은 `/etc/resolv.conf` 가 없어 이름을 못 푼다 | `HTTPS_PROXY` = 기기 안 CONNECT 프록시 (`connect_proxy.py`, 443 만) |
| 도구 다리가 `python mcp_stdio.py` 인데 python 실행 파일이 없다 | 같은 `mcp_stdio.handle()` 을 백엔드 `/mcp` (HTTP MCP) 로 |

한계: 로더 밑에서 돌아 `process.execPath` 가 로더를 가리킨다 — CLI 가 저 자신을 다시 띄우는 기능은 안 될 수 있다.
HTTP MCP 는 stdio 보다 유휴 한계가 짧아, 사람 승인을 오래 기다리는 도구는 끊길 수 있다.

## 검열 윤곽 (SAM)

「전체 검열」이 찾은 박스를 네모 그대로가 아니라 **SAM 2.1 small 윤곽대로** 굽는다 (`backend/censorsam.py`,
`D:\코딩\drafts\censor-kit` 과 같은 방식). 모델은 `android/fetch-sam.ps1` 이 `models/sam/` 에 받는다 (int8 69MB, 깃 밖).
없으면 예전처럼 박스로 굽는다. 탭 S10 울트라에서 832×1216 한 장에 약 2.0~2.7초 (fp32 는 3.3~3.7초, PC 는 둘 다 0.7초).

## 로컬 LLM (API 모드)

설정 ▸ AI 조수 ▸ API 키 ▸ **Local (llama.cpp)** — OpenAI 호환 서버(`/v1/models`, `/v1/chat/completions`)면 된다
(llama-server · LM Studio · Ollama 의 OpenAI 창구). 데스크톱 배포판은 닫아 둔 공급자라 안드로이드판에서만 연다
(`android_main.py` 의 `PEROPIX_LOCAL_LLM`). 서버 주소 칸이 비면 `http://127.0.0.1:8899` (기기 안 서버).
PC 의 서버를 쓰려면 같은 와이파이의 PC 주소(예 `http://192.168.0.10:1234`)를 넣는다 — USB 로 꽂혀 있으면
`adb reverse tcp:8899 tcp:<PC 포트>` 로 기기 안 주소처럼 쓸 수도 있다.

## 데스크톱 기능의 안드로이드 판

화면 코드의 「폴더 열기」·「폴더 고르기」(13곳)는 전부 `backend/files.py` 의 `_open`·`pick_dir` 로 모인다 —
안드로이드에서는 그 둘만 갈아 끼운다 (`python/android_host.py` → `Host.java`).

| 데스크톱 | 안드로이드 |
|---|---|
| 탐색기에서 그림을 고른 채로 보기 | **공유 시트** |
| 폴더 열기 | **「파일」 앱의 PeroPix** 그 폴더로 (`FilesProvider` — workspaces·gallery·logs 만. `data`(토큰)·`plugins`(코드)는 안 보인다) |
| 폴더 찾기 창 | **폴더 고르기 대화창** (PeroPix 안, 새 폴더 만들기 포함) |
| 창에 끌어다 놓기 | 다른 앱에서 **공유 → PeroPix** — 지금 화면의 드롭존이 받는다 (`lib/dropImages`) |
| 창 제목 알림 (큐 끝·승인 요청) | 앱을 내려 둔 동안 **시스템 알림** |
| 백엔드만 다시 띄우기 (플러그인) | **앱 다시 켜기** (파이썬이 앱 프로세스 안이다) |

「파일」 앱의 PeroPix 는 다른 앱의 파일 고르기 창에도 뜬다 — 그림을 메신저에 붙이거나 밖의 그림을 들일 때 쓴다.

## 안 되는 것

- 업데이트 확인 (APK 를 다시 깔아 올린다)
- 창 떼어 내기 (앱 밖 창) — 화면 하나다
- Codex CLI 조수 (안 붙였다)
- APK 에 안 실린 파이썬 의존성이 있는 플러그인 (앱 안에 pip 이 없다 → 「의존성 설치에 실패」, 설치 기록에 없는 이름이 뜬다).
  새로 실으려면 `build.gradle` 의 pip 에 넣는다 — 안드로이드 휠이 없으면 `build-pydantic-core.ps1`·`build-duckdb.ps1` 처럼 짓는다

탭 실측 2026-12-02: 공유 시트 열림·폴더 열기·폴더 고르기·큐 끝 알림·앱 다시 켜기, 사진 선택기로 베이스 이미지,
인페인트 마스크 손으로 칠하기, 검열 붓 → 모자이크 저장, WebP 무손실 저장(EXIF 포함), 번역,
「공유 → PeroPix」 받기, 두 손가락 핀치(30% ↔ 224%), 플러그인 설치·다시 켜기·삭제(카메라 구도 동작, 만화 제작기 콘티를 Claude Code 로),
투명 WebP 썸네일, 태그 굴리기(설치·색인 내려받기·굴리기 한 번 0.2~0.6초·자동완성). 검열 SAM: 탭에서 `/api/censor/segment`, PC 같은 화면에서 박스 → 윤곽 굽기.
만화 글꼴은 원본도 만화 캔버스를 닫아 두어(`COMIC_READY = false`) 화면에서 닿지 않는다.

백엔드 창구 전부는 `smoke_api.py` 로 두드린다 (`adb forward tcp:18770 tcp:8770` 뒤
`python -I android/smoke_api.py http://127.0.0.1:18770/k/<열쇠>`, 열쇠는 logcat 의 `WebSocket /k/…/ws`).
제 이름(`_smoke_…`)으로 만들고 지운다 — 돈 드는 것·업데이트·설치·계정은 안 부른다. 탭 실측 2026-12-02: 141 OK · 0 FAIL.

핀치는 `adb shell input` 이 한 손가락뿐이고 `sendevent` 는 SELinux 가 막아, `app_process` 로
`InputManagerGlobal.injectInputEvent` 를 부르는 작은 dex 로 두 손가락을 넣어 시험했다.

태거(WD EVA02-large, 1.26GB): 앱이 첫 사용 때 받는다. 탭 실측 한 장 5~7초, 태그 정상. 와이파이가 느리면(실측 0.42MB/s ≈ 50분)
PC 에서 받아 USB 로 넣어도 된다 — 앱이 받는 자리와 같다:

```powershell
adb push model.onnx /sdcard/Android/data/com.peropix.app/files/models/tagger/model.onnx
adb push selected_tags.csv /sdcard/Android/data/com.peropix.app/files/models/tagger/selected_tags.csv
```
(파일은 Hugging Face `SmilingWolf/wd-eva02-large-tagger-v3`. 1.26GB 를 메모리에 올릴 때 안드로이드가 다른 앱을 몇 개 정리한다.)

태그 굴리기 색인(960MB, 파일 13개)도 같다 — 앱이 받는다(탭 와이파이 실측 1MB/s ≈ 16분). 급하면 PC 에서
`github.com/mrm987/peropix-plugin-tag-roll` 릴리즈(`index-manifest.json` 의 판)를 받아 USB 로 넣는다 (실측 15초):

```powershell
adb push <받은 폴더>\. /sdcard/Android/data/com.peropix.app/files/plugins/tag-roll/_data/
```

★터치 화면에는 「커서를 댄다」가 없다 — 커서를 대야 나오던 단추(갤러리 폴더 지우기·카드덱 복제/편집/지우기·조수 대화 줄)는
  늘 보인다 (`@media (hover: none)` · `lib/platform` 의 `NO_HOVER`). 숫자 칸은 치는 동안 다시 쓰지 않는다 (검열 문턱).
★손가락으로 누른 뒤에는 말풍선(`data-tip`)을 띄우지 않는다 — 터치는 「떠나는」 사건이 없어 안 사라졌다 (`components/Tip.tsx`).

## 라이선스와 배포 고지

조사한 날 **2026-12-02**. APK 를 남에게 건네거나 올릴 때는 이 절을 따른다.

### 이 판은 무엇인가

- **원본**: PeroPix 3.0 — Copyright (C) 2026 mrm987 — <https://github.com/mrm987/PeroPix3>
- **이 판**: 원본을 안드로이드(갤럭시 탭)용으로 고친 **비공식 포크**다. 2026-12-02 parkjaehyeon12354 가 고쳤다.
  바뀐 곳은 `android/` 폴더 전부와 백엔드·화면 일부다 (`git log master..android-apk`).
- **라이선스**: 원본과 같은 **GNU AGPL v3 이상** (`AGPL-3.0-or-later`, 저장소 뿌리의 `LICENSE`).
  보증은 없다 (AGPL 15·16조).

### 배포할 때 지킬 것 (AGPL)

1. **소스를 함께 공개한다.** 배포하는 APK 와 **정확히 같은 판**의 소스를 받을 수 있어야 한다.
   릴리즈마다 git 태그를 달고(예: `android-v3.0.0`) 그 태그의 소스 링크를 같이 적는다.
2. **라이선스 전문을 함께 건넨다.** APK 안에 실려 있다 (`assets/licenses/LICENSE`, `app/build.gradle` 의 `peropixAssets`).
3. **고쳤다는 사실과 날짜를 적는다.** 원본의 저작권 표시는 지우지 않는다.
4. **받은 사람에게 같은 조건을 건다.** 이 판을 고쳐 다시 배포해도 AGPL 이다.

### 배포 글에 붙일 문구 (복사해서 쓴다)

```
PeroPix 안드로이드판 (비공식 포크)
- 원본: PeroPix 3.0 — Copyright (C) 2026 mrm987 — https://github.com/mrm987/PeroPix3
- 안드로이드 이식·수정: parkjaehyeon12354 (2026-12-02)
- 라이선스: GNU AGPL v3 이상 (AGPL-3.0-or-later). 이 프로그램은 어떠한 보증도 없이 제공됩니다.
- 소스 코드: https://github.com/parkjaehyeon12354/PeroPix3/tree/android-v3.0.0
- 함께 담긴 제3자 구성요소와 라이선스: 위 저장소의 android/README.md 「라이선스와 배포 고지」
- 이 앱은 NovelAI(Anlatan)와 관계없는 비공식 클라이언트입니다. NovelAI 이용약관은 각자 지켜야 합니다.
- Claude Code(Anthropic)는 포함되어 있지 않습니다. 앱에서 받을 때 Anthropic 공식 배포처에서 직접 받으며, 이용은 Anthropic 약관을 따릅니다.
- Portions of this software are copyright © The FreeType Project (www.freetype.org). All rights reserved.
- This software is based in part on the work of the Independent JPEG Group.
```

마지막 두 줄은 영어 그대로 둔다 — FreeType·IJG 라이선스가 **그 문장**을 문서에 넣으라고 정해 두었다.

### ★Claude Code CLI 는 APK 에 넣지 않는다 — 쓰는 사람이 받는다

Claude Code 는 **Anthropic 독점 소프트웨어**다 (패키지의 `LICENSE.md`: 「© Anthropic PBC. All rights reserved.
Use is subject to the Legal Agreements outlined here: https://code.claude.com/docs/en/legal-and-compliance.」).
재배포를 허락하는 조항이 없다. 그래서 다음 규칙을 따른다.

- **공개 배포판**: `local.properties` 의 `claude.dir` 를 **빼고** 짓는다. Claude Code 는 쓰는 사람이 앱의 **받기** 로
  Anthropic 의 공식 배포처(npm)에서 직접 받는다 — 우리가 나르지 않으므로 재배포가 아니다. 이용은 Anthropic 약관을 따른다.
- **Claude 포함판**(`claude.dir`): 자기 기기에 깔아 쓰는 데만 쓴다. **올리거나 남에게 주지 않는다.**
- musl 로더(`libldmusl.so`, MIT)는 **모든 판에** 실린다 — 받은 Claude Code 를 이것으로 띄운다.

### APK 에 함께 담기는 것

라이선스 전문은 `android/licenses/` 와 APK 의 `assets/licenses/third-party/` 에 있다.
파이썬 패키지의 전문은 각 패키지의 `*.dist-info` 안에 실려 간다 (Chaquopy 가 그대로 담는다).

| 무엇 | 라이선스 | 비고 |
|---|---|---|
| PeroPix (원본 + 이 판) | AGPL-3.0-or-later | `LICENSE` |
| 검열 모델 `ntd11_anime_nsfw_segm_v5-variant1.onnx` | AGPL-3.0 (Ultralytics YOLO 계보) | 원본 `THIRD-PARTY.md` 그대로. 공개 페이지의 조건은 원본도 미확인 |
| SAM 2.1 small (검열 윤곽, int8 ONNX) | Apache-2.0 (Meta) | 원 가중치 `facebook/sam2.1-hiera-small`. ONNX 변환 `onnx-community/sam2.1-hiera-small-ONNX` 는 표시 없음 · `sam2.txt` |
| 태그 사전 `tags.json` · `tags-ko.json` | Unlicense · **CC BY-SA 4.0** | 출처·고친 내용은 원본 `THIRD-PARTY.md` |
| 화면 글꼴 Pretendard · Spoqa Han Sans Neo · Gothic A1 · Noto Sans KR | SIL OFL 1.1 | `font-*.txt` |
| React · React DOM · Zustand | MIT | `react.txt` · `zustand.txt` |
| Python 3.13 (Chaquopy 대상 런타임, OpenSSL·SQLite·libffi 등 포함) | PSF-2.0 (포함물은 각자) | `python.txt` |
| Chaquopy (안드로이드 파이썬) | MIT | `chaquopy.txt` |
| musl 동적 로더 `libldmusl.so` (Alpine musl 1.2.6-r3 의 `ld-musl-aarch64.so.1`, sha256 `53282acc…11793`) | MIT | `musl.txt` · `android/musl/` |
| ONNX Runtime for Android 1.32.0 | MIT | `onnxruntime.txt` |
| pydantic-core 2.50.5 · duckdb 2.0.1 (**직접 지은 휠**) | MIT | `pydantic-core.txt` · `duckdb.txt` (짓는 법 `build-pydantic-core.ps1`·`build-duckdb.ps1`). DuckDB 안의 제3자 코드는 DuckDB 소스 `third_party/*` 의 각 라이선스 |
| fastapi · pydantic · anyio · h11 · wsproto · piexif · annotated-types · annotated-doc · typing-inspection | MIT | dist-info |
| starlette · uvicorn · httpx · httpcore · idna · click · numpy | BSD-3-Clause | dist-info |
| Pillow | MIT-CMU | dist-info |
| aiofiles · python-multipart · msgpack · opentelemetry-api | Apache-2.0 | dist-info |
| typing_extensions | PSF-2.0 | dist-info |
| certifi | MPL-2.0 (AGPL 과 호환) | dist-info |
| numpy·Pillow 가 쓰는 네이티브 (Chaquopy 판) | OpenBLAS BSD-3 · libjpeg-turbo (IJG·BSD) · FreeType (FTL) · libgfortran (GPLv3 + GCC 런타임 예외) · libc++ (Apache-2.0 + LLVM 예외) | `openblas.txt` · `libjpeg-turbo.txt` · 위 고지 문구 두 줄 |

APK 에 **안 실리고** 쓰는 사람이 받는 것 — 배포자가 따로 고지할 것은 없다:
Claude Code(Anthropic 약관, 위) · 태거 모델(SmilingWolf WD EVA02, Apache-2.0) · 태그 굴리기 플러그인과 색인(그 저장소의 조건) · 만화 글꼴(원본 서버).

### 새 판을 낼 때

- 의존성을 바꾸면 위 표와 `android/licenses/` 를 함께 고친다. 파이썬 패키지는
  `android/app/build/python/pip/release/**/METADATA` 의 `License-Expression`·`Classifier` 로 뽑는다.
- 릴리즈에 태그를 달고, 배포 글의 소스 링크를 그 태그로 바꾼다.
