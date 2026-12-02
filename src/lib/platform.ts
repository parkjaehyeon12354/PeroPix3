/** 지금 맥에서 도는가 — 맥 웹뷰(WKWebView)의 UA 에는 `Macintosh` 가 들어 있다.
 *  ★창 모양(신호등 버튼·크기 조절)과 웹뷰 차이를 가르는 데만 쓴다. 단축키는 이것으로 가르지 않는다 —
 *    `ctrlKey || metaKey` 를 함께 받는 것이 이 앱의 방식이다. */
export const IS_MAC = typeof navigator !== "undefined" && /Macintosh/.test(navigator.userAgent);

/** 안드로이드 껍데기(`android/`)의 웹뷰인가 — 껍데기가 `PeroAndroid` 다리를 꽂아 준다 (`MainActivity.Bridge`). */
export const IS_ANDROID = typeof window !== "undefined" && "PeroAndroid" in window;

/** 안드로이드에서 앱을 다시 켠다 — 데스크톱 껍데기의 `restart_backend` 자리 (파이썬이 프로세스째라 통째로) */
export const androidRestart = () => (window as unknown as { PeroAndroid: { restart(): void } }).PeroAndroid.restart();

/** 커서를 댈 수 없는 화면인가 (터치 태블릿) — 커서를 대야 나오는 단추를 늘 보인다.
 *  ★`globals.css` 의 `@media (hover: none)` 과 같은 판정이다. 마우스가 있는 데스크톱은 거짓 */
export const NO_HOVER = typeof window !== "undefined" && !!window.matchMedia?.("(hover: none)").matches;
