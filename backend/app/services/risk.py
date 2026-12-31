"""Reviewer prioritization, never a payment or fraud decision."""

import logging
from functools import lru_cache
import numpy as np
from ..config import ROOT, get_settings

WEIGHTS = dict(
    duplicate=75,
    semantic=60,
    gstin_invalid=50,
    gst_split=40,
    item_mismatch=35,
    total_mismatch=55,
    unusual_amount=40,
    date_check=35,
    missing_field=35,
    low_confidence=15,
    anomaly=35,
    quality=20,
    conflict=65,
    supplier=70,
    quantity=45,
    price=45,
    order=35,
    policy=0,
    currency=30,
)
ACTIONS = dict(
    duplicate="Compare the earlier document and payment register.",
    semantic="Check both descriptions and confirm whether goods were supplied twice.",
    anomaly="Check prior approved amounts and ask the supplier to substantiate the change.",
    gstin_invalid="Confirm the registration against the supplier record.",
    gst_split="Verify the place of supply and tax breakdown.",
    order="Obtain the purchase order and goods receipts.",
    supplier="Confirm the supplier identity with purchasing.",
    quantity="Recount received units against the delivery note.",
    price="Verify agreed prices against the order.",
    conflict="Request the original directly from the supplier.",
    policy="Obtain manual approval under the configured policy.",
)


def score(flags) -> int:
    weights = WEIGHTS | get_settings().risk_weights
    return min(100, sum(max(0, weights.get(kind, 25)) for kind in {x.type for x in flags}))


def band(points: int) -> str:
    return "High" if points >= 60 else "Medium" if points >= 30 else "Low"


@lru_cache(maxsize=1)
def _model():
    folder = ROOT / "models" / "minilm"
    if not (folder / "model_quint8_avx2.onnx").exists():
        return None
    from tokenizers import Tokenizer
    import onnxruntime as ort

    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    if hasattr(tokenizer, "compile"):
        tokenizer.padding = None
        tokenizer = tokenizer.compile()
    else:
        tokenizer.no_padding()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    return tokenizer, ort.InferenceSession(
        str(folder / "model_quint8_avx2.onnx"), opts, providers=["CPUExecutionProvider"]
    )


def similarity(left: str, right: str) -> float | None:
    try:
        loaded = _model()
        if not loaded:
            return None
        tokenizer, session = loaded

        def embed(text):
            ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
            vector = session.run(
                None, dict(input_ids=ids, attention_mask=np.ones_like(ids), token_type_ids=np.zeros_like(ids))
            )[0][0].mean(axis=0)
            return vector / max(np.linalg.norm(vector), 1e-8)

        return float(embed(left) @ embed(right))
    except Exception:
        logging.getLogger("billsahi").warning("Semantic model unavailable")
        return None


@lru_cache(maxsize=16)
def _forest(history: tuple[int, ...]):
    from sklearn.ensemble import IsolationForest

    return IsolationForest(n_estimators=64, random_state=42, n_jobs=1).fit(np.array(history).reshape(-1, 1))


def anomaly(history: list[int], amount: int) -> float | None:
    if len(history) < 20 or len(set(history)) < 4:
        return None
    return float(-_forest(tuple(history[-500:])).score_samples([[amount]])[0])
