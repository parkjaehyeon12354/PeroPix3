# PeroPix for Android (갤럭시 탭)

데스크톱 PeroPix 를 **태블릿 단독으로** 돌리는 APK. PC 가 필요 없다 — 그림은 원래도 NovelAI 가 만든다.

## 어떻게 도나

| 데스크톱 | 안드로이드 |
|---|---|
| Tauri 창 (`src-tauri/`) | `MainActivity` 의 WebView |
| 임베드 파이썬 + `backend/server.py` | Chaquopy 파이썬 3.13 + **같은** `backend/` (`python/android_main.py` 가 띄운다) |
| `onnxruntime` (검열·태거) | 자바 onnxruntime-android (`OrtBridge.java` + `python/onnxruntime/` 대역) |
| pydantic v2 | pydantic v1 (pydantic-core 는 안드로이드 휠이 없다 — `model_dump`·`model_copy` 만 잇는다) |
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

## 안 되는 것

- 업데이트 확인 (APK 를 다시 깔아 올린다)
- 「폴더 열기」·폴더 고르기 (탐색기가 없다)
- Claude Code / Codex CLI 조수 (바깥 실행 파일). API 키로 쓰는 조수는 된다.
