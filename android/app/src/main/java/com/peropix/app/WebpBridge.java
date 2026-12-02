package com.peropix.app;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/**
 * 파이썬 Pillow 의 WebP 대역(`python/pil_webp.py`)이 부르는 자리.
 * ★Chaquopy 의 Pillow 는 libwebp 없이 지어져 있다 — 썸네일·저장이 전부 WebP 라 안드로이드 코덱을 빌린다.
 * ★픽셀은 **곱하지 않은(straight) RGBA** 로 주고받는다. Pillow 가 그렇게 쓰고, 미리 곱하면 반투명 색이 어긋난다.
 */
public final class WebpBridge {
    public static byte[] encode(byte[] rgba, int w, int h, boolean lossless, int quality) {
        Bitmap b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        b.setPremultiplied(false);
        b.copyPixelsFromBuffer(ByteBuffer.wrap(rgba));
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        b.compress(lossless ? Bitmap.CompressFormat.WEBP_LOSSLESS : Bitmap.CompressFormat.WEBP_LOSSY, quality, out);
        b.recycle();
        return out.toByteArray();
    }

    /** → [RGBA 바이트, 폭, 높이, 알파가 있나] — 못 읽으면 null */
    public static Object[] decode(byte[] data) {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inPremultiplied = false;
        o.inPreferredConfig = Bitmap.Config.ARGB_8888;
        Bitmap b = BitmapFactory.decodeByteArray(data, 0, data.length, o);
        if (b == null) return null;
        ByteBuffer buf = ByteBuffer.allocate(b.getByteCount());
        b.copyPixelsToBuffer(buf);
        Object[] r = {buf.array(), b.getWidth(), b.getHeight(), b.hasAlpha()};
        b.recycle();
        return r;
    }
}
