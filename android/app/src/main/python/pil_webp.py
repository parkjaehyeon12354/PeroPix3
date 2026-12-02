"""Pillow 의 WebP 대역 — Chaquopy 의 Pillow 는 libwebp 없이 지어져 `save(..., "WEBP")` 가 KeyError 로 죽는다.

★썸네일·고정 썸네일·검열 미리보기·「WebP 로 저장」이 전부 WebP 라, 안드로이드 코덱(`WebpBridge.java`)을
  Pillow 의 WEBP 열기/저장 자리에 꽂는다. backend/ 는 손대지 않는다.
★EXIF(생성 정보)는 코덱이 못 싣는다 — 파일 구조(RIFF)에 직접 끼운다 (`with_exif`). 읽을 때도 직접 꺼낸다.
★Pillow 처럼 쓰는 키만 받는다: `lossless`, `quality`, `exif`. 나머지(`method` 등)는 무시한다.
"""
from __future__ import annotations

import io
import struct

from PIL import Image, ImageFile

#: (encode(rgba, w, h, lossless, quality) -> bytes, decode(data) -> (rgba, w, h, has_alpha) | None)
_codec = None


def _chunks(data: bytes):
    """RIFF 안의 덩이들 — (이름, 내용, 시작, 끝)."""
    i = 12
    while i + 8 <= len(data):
        n = struct.unpack("<I", data[i + 4 : i + 8])[0]
        end = i + 8 + n + (n & 1)
        yield data[i : i + 4], data[i + 8 : i + 8 + n], i, end
        i = end


def with_exif(data: bytes, exif: bytes, size: tuple[int, int], alpha: bool) -> bytes:
    """단순 WebP(VP8/VP8L) 또는 확장 WebP(VP8X) 에 EXIF 덩이를 붙인다."""
    first = next(_chunks(data), None)
    if first and first[0] == b"VP8X":
        flags = bytearray(first[1])
        flags[0] |= 0x08  # EXIF 있음
        head = b"VP8X" + struct.pack("<I", len(flags)) + bytes(flags)
        rest = data[first[3] :]
    else:
        w, h = size
        flags = 0x08 | (0x10 if alpha else 0)
        head = b"VP8X" + struct.pack("<I", 10) + bytes([flags, 0, 0, 0]) + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
        rest = data[12:]
    ex = b"EXIF" + struct.pack("<I", len(exif)) + exif + (b"\0" if len(exif) & 1 else b"")
    body = b"WEBP" + head + rest + ex
    return b"RIFF" + struct.pack("<I", len(body)) + body


def _accept(prefix: bytes) -> bool:
    return prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP"


class WebPImageFile(ImageFile.ImageFile):
    format = "WEBP"
    format_description = "WebP (Android codec)"

    def _open(self):
        data = self.fp.read()
        got = _codec[1](data)
        if not got:
            raise SyntaxError("WebP 를 읽지 못했습니다")
        px, w, h, alpha = got
        for name, payload, _, _ in _chunks(data):
            if name == b"EXIF":
                self.info["exif"] = payload
        self._size = (int(w), int(h))
        self._mode = "RGBA" if alpha else "RGB"
        # ★풀린 픽셀을 Pillow 의 raw 디코더로 넘긴다 — 나머지(load·convert·crop)는 평소대로 돈다
        self.fp = io.BytesIO(bytes(px))
        self.tile = [("raw", (0, 0) + self._size, 0, ("RGBA" if alpha else "RGBX", 0, 1))]
        # ★★파일 이름을 지운다 (탭 실측: 투명 WebP 썸네일이 「buffer is not large enough」로 깨졌다). 파일에서 열었고
        #   raw 모드가 그림 모드와 같으면(RGBA) Pillow 가 **원본 파일을 mmap** 해 풀린 픽셀로 읽으려 드는데, 원본은
        #   압축된 WebP 라 크기가 안 맞는다. 이름이 비면 위의 BytesIO 를 읽는다. (점검이 BytesIO 로 열어 못 잡았다)
        self.filename = ""


def _save(im: Image.Image, fp, filename) -> None:
    info = im.encoderinfo
    alpha = "A" in im.getbands() or "transparency" in im.info
    rgba = im.convert("RGBA")
    lossless = bool(info.get("lossless"))
    quality = 100 if lossless else int(info.get("quality", 80))
    data = bytes(_codec[0](rgba.tobytes(), rgba.width, rgba.height, lossless, quality))
    exif = info.get("exif") or b""
    if isinstance(exif, Image.Exif):
        exif = exif.tobytes()
    if exif.startswith(b"Exif\x00\x00"):  # Pillow 처럼 머리는 떼고 싣는다
        exif = exif[6:]
    if exif:
        data = with_exif(data, exif, rgba.size, alpha)
    fp.write(data)


def install(encode, decode) -> None:
    """Pillow 가 제 플러그인을 다 읽은 **뒤에** 덮어쓴다 (그 전이면 Pillow 의 WebP 플러그인이 다시 덮는다)."""
    global _codec
    _codec = (encode, decode)
    Image.init()
    Image.register_open("WEBP", WebPImageFile, _accept)
    Image.register_save("WEBP", _save)
    Image.register_extension("WEBP", ".webp")
    Image.register_mime("WEBP", "image/webp")


def install_android() -> None:
    from java import jclass

    w = jclass("com.peropix.app.WebpBridge")

    def decode(data: bytes):
        r = w.decode(data)
        return None if r is None else (r[0], int(r[1]), int(r[2]), bool(r[3]))

    install(w.encode, decode)
