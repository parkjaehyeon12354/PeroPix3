"""`onnxruntime` 대역 — 안드로이드에는 파이썬 휠이 없어 **자바 ORT**(onnxruntime-android)를 부른다.

★`censor.py`·`censorsam.py`·`tagger.py` 가 쓰는 만큼만 흉내 낸다: `InferenceSession(path, opts, providers)`,
  `get_inputs()[0].name/.shape`, `get_modelmeta().custom_metadata_map`, `run(None, {name: arr, …})`.
  입력은 float32·int64, 출력은 float32 만 다룬다. 더 쓰게 되면 여기와 `OrtBridge.java` 에 더한다.
"""
from __future__ import annotations

import numpy as np
from java import jclass

_B = jclass("com.peropix.app.OrtBridge")


def get_available_providers() -> list[str]:
    return ["CPUExecutionProvider"]


class SessionOptions:
    log_severity_level = 3


class _Node:
    def __init__(self, name: str, shape: list):
        self.name, self.shape = name, shape


class _Meta:
    def __init__(self, m: dict):
        self.custom_metadata_map = m


class InferenceSession:
    def __init__(self, path, sess_options=None, providers=None, **_):
        self._s = _B.open(str(path))
        # ★파이썬 ORT 는 동적 축을 문자열로 준다 — `censor._load` 가 int 인지로 가른다
        shape = [int(d) if d >= 0 else "dyn" for d in _B.inputShape(self._s)]
        self._inputs = [_Node(str(_B.inputName(self._s)), shape)]
        kv = [str(x) for x in _B.meta(self._s)]
        self._meta = dict(zip(kv[::2], kv[1::2]))

    def get_inputs(self):
        return self._inputs

    def get_modelmeta(self):
        return _Meta(self._meta)

    def run(self, output_names, feeds: dict):
        names, datas, shapes, types = [], [], [], []
        for k, v in feeds.items():
            a = np.ascontiguousarray(v)
            if a.dtype != np.int64:
                a = a.astype(np.float32, copy=False)
            names.append(k)
            datas.append(a.tobytes())
            shapes.append([int(d) for d in a.shape])
            types.append(1 if a.dtype == np.int64 else 0)
        res = _B.run(self._s, names, datas, shapes, types)
        # [데이터0, 모양0, 데이터1, 모양1, …] — 자바 float[] 는 버퍼 규약이라 복사 한 번이다
        return [np.array(res[i], dtype=np.float32).reshape([int(d) for d in res[i + 1]])
                for i in range(0, len(res), 2)]
