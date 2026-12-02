package com.peropix.app;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.ArrayList;
import java.util.Collections;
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
        try {
            so.addXnnpack(Collections.emptyMap());   // ARM CPU 가속 — 없으면 기본 CPU
        } catch (Exception ignored) {
        }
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

    /** 입력 하나(float32, 파이썬 바이트) → 출력 전부 [float[], long[] 모양, …] */
    public static Object[] run(OrtSession s, byte[] data, long[] shape) throws OrtException {
        FloatBuffer fb = ByteBuffer.wrap(data).order(ByteOrder.nativeOrder()).asFloatBuffer();
        try (OnnxTensor in = OnnxTensor.createTensor(ENV, fb, shape);
             OrtSession.Result r = s.run(Collections.singletonMap(inputName(s), in))) {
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
    }
}
