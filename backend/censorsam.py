"""찾은 상자 안의 **윤곽**을 SAM 2.1 small 로 딴다 — 검열이 네모가 아니라 모양대로 가린다.

★센서 킷(`censor-kit`)과 같은 방식이다: 위치는 검출기(`censor.detect`)가, 모양은 SAM 이 정한다.
  킷은 torch·ultralytics 로 돌리는데 그것은 탭에 못 올라가서, 같은 모델의 ONNX 판을 쓴다
  (Hugging Face `onnx-community/sam2.1-hiera-small-ONNX` 의 `vision_encoder` · `prompt_encoder_mask_decoder`).
  `models/sam/` 에 두면 켜지고, 없으면 `available()` 이 False 라 화면이 예전처럼 상자로 굽는다.
★**int8 판을 쓴다** (`<이름>_int8.onnx`, 없으면 fp32). 탭 실측 2026-12-02: fp32 3.3~3.7초 → int8 2.0~2.7초,
  APK 115MB 작다. 윤곽은 fp32 와 IoU 0.94~1.00 (PC 에서는 속도 차이 없음).
★전처리는 그 판의 `preprocessor_config.json` 그대로: 1024×1024 로 **늘려 맞추고**(비율 무시) /255 · ImageNet 평균·편차.
  그래서 상자도 가로·세로를 따로 1024 기준으로 옮기고, 256×256 마스크도 원래 크기로 그냥 늘리면 된다.
★상자만 줄 때는 점을 **0개**로 넘긴다 (`input_points` 의 점 축이 0). 라벨 -1 로 한 점을 채우면 상자 수와 축이 안 맞아 죽는다.
★**덜 가리는 쪽이 사고다** (`censorMask.burnBoxes` 의 ★주): 킷처럼 5px 넓히고, 윤곽을 못 딴 상자는 상자 그대로 칠한다.
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "sam"
SIZE = 1024
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)[:, None, None]
_STD = np.array([0.229, 0.224, 0.225], np.float32)[:, None, None]
#: ★추론은 한 번에 하나 — `censor._RUN` 과 같은 까닭 (같은 세션을 두 스레드가 돌리면 네이티브로 죽는다)
_RUN = threading.Lock()
_S: tuple | None = None


def _model(stem: str) -> Path | None:
    """같은 판의 int8(`<이름>_int8.onnx`)이 있으면 그것을, 없으면 fp32 를. 둘 다 없으면 None."""
    for f in (f"{stem}_int8.onnx", f"{stem}.onnx"):
        if (MODEL_DIR / f).is_file():
            return MODEL_DIR / f
    return None


def available() -> bool:
    return bool(_model("vision_encoder") and _model("prompt_encoder_mask_decoder"))


def _sessions():
    global _S
    if _S is None:
        import onnxruntime as ort

        so = ort.SessionOptions()
        so.log_severity_level = 3
        mk = lambda stem: ort.InferenceSession(str(_model(stem)), so, providers=["CPUExecutionProvider"])
        _S = (mk("vision_encoder"), mk("prompt_encoder_mask_decoder"))
    return _S


def segment(img: Image.Image, boxes: list[list[float]]) -> np.ndarray:
    """상자마다 윤곽 → (H, W) uint8 라벨. 0 = 비었음, k = `boxes[k-1]` 의 자리 (먼저 온 상자가 이긴다)."""
    im = img.convert("RGB")
    W, H = im.size
    out = np.zeros((H, W), np.uint8)
    if not boxes:
        return out
    x = np.asarray(im.resize((SIZE, SIZE), Image.BILINEAR), np.float32).transpose(2, 0, 1) / 255.0
    x = np.ascontiguousarray(((x - _MEAN) / _STD)[None], dtype=np.float32)
    sx, sy = SIZE / W, SIZE / H
    b = np.array([[[x1 * sx, y1 * sy, x2 * sx, y2 * sy] for x1, y1, x2, y2 in boxes]], np.float32)
    with _RUN:
        enc, dec = _sessions()
        e0, e1, e2 = enc.run(None, {"pixel_values": x})[:3]
        iou, masks, obj = dec.run(None, {
            "input_points": np.zeros((1, 1, 0, 2), np.float32),
            "input_labels": np.zeros((1, 1, 0), np.int64),
            "input_boxes": b,
            "image_embeddings.0": e0, "image_embeddings.1": e1, "image_embeddings.2": e2,
        })[:3]
    for k, (x1, y1, x2, y2) in enumerate(boxes):
        logit = masks[0, k, int(np.argmax(iou[0, k]))]
        m = np.asarray(Image.fromarray(logit.astype(np.float32), "F").resize((W, H), Image.BILINEAR)) > 0
        if obj[0, k].max() < 0 or not m.any():  # 못 땄다 → 상자 그대로
            m = np.zeros((H, W), bool)
            m[max(0, int(y1)):int(np.ceil(y2)), max(0, int(x1)):int(np.ceil(x2))] = True
        m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))) > 127
        out[m & (out == 0)] = min(k + 1, 255)
    return out
