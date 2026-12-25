"""Unity로 보내는 배열 파일. 구조: 'FEA1' + 머리말 길이(int32) + JSON 머리말 + 배열 데이터"""
import json
import struct
import numpy as np

TYPES = {"f4": "<f4", "i4": "<i4"}


def pack(arrays, meta=None):
    head, blobs, offset = [], [], 0
    for name, a in arrays.items():
        a = np.asarray(a)
        kind = "f4" if a.dtype.kind == "f" else "i4"
        raw = a.astype(TYPES[kind]).tobytes()
        head.append({"name": name, "type": kind, "cols": 1 if a.ndim == 1 else a.shape[1],
                     "rows": len(a), "offset": offset})
        blobs.append(raw)
        offset += len(raw)
    h = json.dumps({"arrays": head, "meta": meta or {}}, ensure_ascii=False).encode()
    h += b" " * (-len(h) % 4)           # 데이터가 4바이트 경계에서 시작하게 맞춤
    return b"FEA1" + struct.pack("<i", len(h)) + h + b"".join(blobs)


def unpack(raw):
    assert raw[:4] == b"FEA1"
    n = struct.unpack("<i", raw[4:8])[0]
    head = json.loads(raw[8:8 + n])
    out = {}
    for h in head["arrays"]:
        a = np.frombuffer(raw, TYPES[h["type"]], h["rows"] * h["cols"], 8 + n + h["offset"])
        out[h["name"]] = a if h["cols"] == 1 else a.reshape(-1, h["cols"])
    return out, head["meta"]
