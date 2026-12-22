"""Single-query embedding latency on native CPU (PyTorch, 1 query at a time) as a LOWER-BOUND proxy for in-browser
ONNX/WASM inference, which was not run (ONNX weights not downloaded). Also brute-force scoring cost in numpy over
287,278 vectors for the binary and int8 layouts (random data; only timing matters).
Usage: HF_HUB_OFFLINE=1 python query_latency.py. Writes results/query_latency.json.
"""
import json
import time

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from common import MODELS, QWEN_TASK, RES
from crosslang_queries import QUERIES

torch.set_num_threads(4)  # browsers typically get a few WASM threads at most
qs = [q[3] for q in QUERIES]
out = {"threads": 4}
for m in ("minilm", "qwen3"):
    hf, rev = MODELS[m]
    model = SentenceTransformer(hf, device="cpu", revision=rev, model_kwargs={"dtype": torch.float32})
    pr = f"Instruct: {QWEN_TASK}\nQuery:" if m == "qwen3" else None
    model.encode(qs[:2], prompt=pr)
    t = []
    for q in qs:
        t0 = time.perf_counter(); model.encode([q], prompt=pr); t.append(time.perf_counter() - t0)
    out[m] = dict(cpu_ms_median=round(float(np.median(t)) * 1000), cpu_ms_max=round(float(np.max(t)) * 1000), n=len(t))
    del model
rng = np.random.default_rng(0)
N = 287278
B = rng.integers(0, 256, (N, 128), dtype=np.uint8)            # 1024-bit binary
q = rng.standard_normal(1024).astype(np.float32)
t0 = time.perf_counter()
bits = np.unpackbits(B, axis=1).astype(np.float32)             # asym: float query . (+-1) docs
s = bits @ (2 * q) - q.sum()
out["numpy_binary1024_asym_ms"] = round((time.perf_counter() - t0) * 1000)
I8 = rng.integers(-127, 128, (N, 256), dtype=np.int8)
t0 = time.perf_counter(); s = I8.astype(np.float32) @ q[:256]
out["numpy_int8_256_ms"] = round((time.perf_counter() - t0) * 1000)
(RES / "query_latency.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
