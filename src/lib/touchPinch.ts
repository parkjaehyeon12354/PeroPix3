/** 두 손가락 핀치 → **Ctrl+휠** (안드로이드 태블릿).
 *
 *  ★이 앱의 확대·축소는 전부 Ctrl+휠이다 (캔버스·편집기·검열·마스크 편집기). 데스크톱 크롬도 터치패드 핀치를
 *    Ctrl+휠로 보내므로, 같은 꼴로 만들어 두 손가락 사이 자리에 떨구면 고칠 곳 없이 전부 핀치로 된다.
 *  ★배율이 한 칸(STEP)만큼 바뀔 때마다 휠 한 번이다 — 받는 쪽이 한 번에 25% 씩 움직인다 (`lib/zoomView`).
 */
const STEP = 1.15;

export function installTouchPinch(): void {
  let base = 0;
  const dist = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);

  document.addEventListener("touchstart", (e) => {
    if (e.touches.length === 2) base = dist(e.touches);
  }, { passive: true });

  document.addEventListener("touchmove", (e) => {
    if (e.touches.length !== 2 || !base) return;
    e.preventDefault(); // 두 손가락으로 목록이 같이 굴러가지 않게
    const d = dist(e.touches);
    const r = d / base;
    if (r < STEP && r > 1 / STEP) return;
    base = d;
    const x = (e.touches[0].clientX + e.touches[1].clientX) / 2;
    const y = (e.touches[0].clientY + e.touches[1].clientY) / 2;
    (document.elementFromPoint(x, y) ?? document.body).dispatchEvent(
      new WheelEvent("wheel", { deltaY: r > 1 ? -100 : 100, ctrlKey: true, clientX: x, clientY: y, bubbles: true, cancelable: true }),
    );
  }, { passive: false });

  document.addEventListener("touchend", (e) => {
    if (e.touches.length < 2) base = 0;
  }, { passive: true });
}
