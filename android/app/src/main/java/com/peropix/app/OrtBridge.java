package com.peropix.app;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import ai.onnxruntime.NodeInfo;
import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OnnxValue;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtException;
import ai.onnxruntime.OrtLoggingLevel;
import ai.onnxruntime.OrtSession;
import ai.onnxruntime.TensorInfo;

/** 파이썬 `onnxruntime` 대역(`python/onnxruntime/__init__.py`)이 부르는 자리. float32 입출력만 다룬다. */
public final class OrtBridge {
    private static final OrtEnvironment ENV = OrtEnvironment.getEnvironment();

    public static OrtSession open(String path) throws OrtException {
        OrtSession.SessionOptions so = new OrtSession.SessionOptions();
        so.setSessionLogLevel(OrtLoggingLevel.ORT_LOGGING_LEVEL_ERROR);
        // ★XNNPACK 은 붙이지 않는다 — 검열 모델(동적 입력)에서 run 이 네이티브로 죽었다 (탭 S10 울트라 실측)
        return ENV.createSession(path, so);
    }

    private static NodeInfo firstInput(OrtSession s) throws OrtException {
        return s.getInputInfo().values().iterator().next();
    }

    public static String inputName(OrtSession s) throws OrtException {
        return firstInput(s).getName();
    }

    public static long[] inputShape(OrtSession s) throws OrtException {
        return ((TensorInfo) firstInput(s).getInfo()).getShape();
    }

    /** 사용자 메타데이터를 [키, 값, 키, 값 …] 으로 */
    public static String[] meta(OrtSession s) throws OrtException {
        Map<String, String> m = s.getMetadata().getCustomMetadata();
        List<String> out = new ArrayList<>();
        for (Map.Entry<String, String> e : m.entrySet()) {
            out.add(e.getKey());
            out.add(e.getValue());
        }
        return out.toArray(new String[0]);
    }

    /** 이름 붙은 입력들(파이썬 바이트 · 형 0 = float32, 1 = int64) → 출력 전부 [float[], long[] 모양, …].
     *  ★SAM 디코더는 입력이 여섯이고 int64 와 **크기 0** 텐서(점 0개)가 섞인다 (`backend/censorsam.py`) */
    public static Object[] run(OrtSession s, String[] names, byte[][] datas, long[][] shapes, int[] types)
            throws OrtException {
        Map<String, OnnxTensor> in = new HashMap<>();
        try {
            for (int i = 0; i < names.length; i++) {
                ByteBuffer bb = ByteBuffer.wrap(datas[i]).order(ByteOrder.nativeOrder());
                in.put(names[i], types[i] == 1
                        ? OnnxTensor.createTensor(ENV, bb.asLongBuffer(), shapes[i])
                        : OnnxTensor.createTensor(ENV, bb.asFloatBuffer(), shapes[i]));
            }
            try (OrtSession.Result r = s.run(in)) {
                List<Object> out = new ArrayList<>();
                for (Map.Entry<String, OnnxValue> e : r) {
                    OnnxTensor t = (OnnxTensor) e.getValue();
                    FloatBuffer o = t.getFloatBuffer();
                    float[] arr = new float[o.remaining()];
                    o.get(arr);
                    out.add(arr);
                    out.add(t.getInfo().getShape());
                }
                return out.toArray();
            }
        } finally {
            for (OnnxTensor t : in.values()) t.close();
        }
    }
}
