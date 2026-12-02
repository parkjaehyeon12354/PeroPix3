# 실행: python -I android/check_pil_webp.py android/app/src/main/python   (데스크톱 Pillow + piexif 필요)
"""pil_webp 자체 점검 — 데스크톱 Pillow 의 진짜 libwebp 를 안드로이드 코덱 자리에 꽂아 돌린다."""
import io, sys
sys.path.insert(0, sys.argv[1])
import piexif, piexif.helper
from PIL import Image, WebPImagePlugin as real
import pil_webp

def real_encode(rgba, w, h, lossless, q):
    im = Image.frombytes("RGBA", (w, h), rgba); im.encoderinfo = {"lossless": lossless, "quality": q}
    buf = io.BytesIO(); real._save(im, buf, "x.webp"); return buf.getvalue()

def real_decode(data):
    im = real.WebPImageFile(io.BytesIO(data)); a = "A" in im.getbands()
    return im.convert("RGBA").tobytes(), im.width, im.height, a

pil_webp.install(real_encode, real_decode)
assert Image.SAVE["WEBP"] is pil_webp._save and Image.OPEN["WEBP"][0] is pil_webp.WebPImageFile

src = Image.new("RGBA", (37, 21), (10, 200, 30, 255)); src.putpixel((3, 4), (255, 0, 0, 128))
exif = piexif.dump({"0th": {}, "Exif": {piexif.ExifIFD.UserComment: piexif.helper.UserComment.dump('{"prompt":"1girl"}')}})
for lossless in (True, False):
    buf = io.BytesIO(); src.save(buf, format="WEBP", lossless=lossless, quality=90, exif=exif)
    data = buf.getvalue()
    # 1) 진짜 libwebp 가 우리 파일을 읽고 EXIF 를 본다 (= 다른 앱·PC 에서도 정보가 산다)
    r = real.WebPImageFile(io.BytesIO(data))
    uc = piexif.helper.UserComment.load(piexif.load(r.info["exif"])["Exif"][piexif.ExifIFD.UserComment])
    assert uc == '{"prompt":"1girl"}', uc
    assert r.size == src.size and "A" in r.getbands()
    # 2) 우리 열기 길: 모양·알파·EXIF·(무손실이면) 픽셀까지
    o = Image.open(io.BytesIO(data)); o.load()
    assert isinstance(o, pil_webp.WebPImageFile) and o.mode == "RGBA" and o.size == src.size
    assert o.getexif().get_ifd(0x8769)[piexif.ExifIFD.UserComment]
    if lossless: assert o.tobytes() == src.tobytes()
    print("ok", "lossless" if lossless else "lossy+alpha", data[12:16], len(data), "bytes")
# 3) 알파 없는 그림은 RGB 로 열린다
buf = io.BytesIO(); src.convert("RGB").save(buf, "WEBP", quality=80); o = Image.open(io.BytesIO(buf.getvalue()))
assert o.mode == "RGB", o.mode; o.convert("RGBA").tobytes(); print("ok rgb", buf.getvalue()[12:16])
print("ALL OK")
