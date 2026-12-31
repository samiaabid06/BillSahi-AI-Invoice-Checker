"""Run the fine-tuned LayoutLMv3 model. PyTorch and Transformers are loaded only when a trained model exists."""
import json
import logging
import threading

from ..config import get_settings
from .ocr import Line

log = logging.getLogger("billsahi")
WINDOW, STRIDE = 512, 128
_state: dict = {}
_lock = threading.Lock()


def available() -> bool:
    """True when a trained model is in MODEL_DIR and can be loaded. The result is remembered until a restart."""
    if "ready" not in _state:
        with _lock:
            if "ready" not in _state:
                _state["ready"] = _load()
    return _state["ready"]


def engine_name() -> str:
    if not available():
        return "rules"
    return "layoutlmv3-adapter" if "adapter" in _state else "layoutlmv3"


def _load() -> bool:
    folder = get_settings().model_dir
    if (folder / "adapter.json").is_file():
        try:
            from safetensors.torch import load_file
            from .layout_adapter import Encoder, InvoiceAdapter
            from .extraction import FIELD_NAMES
            from ..config import ROOT

            config = json.loads((folder / "adapter.json").read_text(encoding="utf8"))
            labels = config["labels"]
            expected = ["O"] + [f"{prefix}-{field.upper()}" for field in FIELD_NAMES for prefix in ("B", "I")]
            if labels != expected or config["rank"] != 16:
                raise ValueError("Incompatible adapter")
            adapter = InvoiceAdapter(len(labels))
            adapter.load_state_dict(load_file(folder / "adapter.safetensors"))
            encoder = Encoder(ROOT / "models" / "layoutlmv3-base")
            _state.update(encoder=encoder, adapter=adapter.eval(), labels=dict(enumerate(labels)))
            log.info("GST LayoutLMv3 adapter ready on CPU.")
            return True
        except Exception as exc:
            log.warning("GST adapter unavailable (%s). Using rules.", type(exc).__name__)
            return False
    if not (folder / "config.json").exists():
        log.info("No trained model in %s. The rule extractor is used.", folder)
        return False
    try:
        import torch
        from transformers import AutoModelForTokenClassification, AutoProcessor

        wanted = get_settings().model_device
        cuda = torch.cuda.is_available() and wanted != "cpu"
        if wanted == "cuda" and not cuda:
            log.warning("MODEL_DEVICE is cuda, but PyTorch cannot use a GPU here. The CPU is used.")
        processor = AutoProcessor.from_pretrained(folder, apply_ocr=False, local_files_only=True)
        model = AutoModelForTokenClassification.from_pretrained(folder, local_files_only=True)
        from .extraction import FIELD_NAMES
        if not {f"B-{name.upper()}" for name in FIELD_NAMES}.issubset(model.config.id2label.values()):
            raise ValueError("Expected fine-tuned invoice BIO labels")
        model.eval().to("cuda" if cuda else "cpu")
        if cuda:
            model.half()
        _state.update(torch=torch, processor=processor, model=model)
        log.info("LayoutLMv3 is ready on %s.", "the GPU" if cuda else "the CPU")
        return True
    except Exception:
        log.error("The trained model could not be loaded. The rule extractor is used.")
        return False


def to_words(lines: list[Line]) -> tuple[list[str], list[tuple], list[int]]:
    """Split each OCR line into words. All words keep the box of their line, exactly as in training."""
    words, boxes, owner = [], [], []
    for index, line in enumerate(lines):
        for word in line.text.split():
            words.append(word)
            boxes.append(line.box)
            owner.append(index)
    return words, boxes, owner


def predict_words(torch, processor, model, image, words, boxes):
    """Label probabilities for each word. Long pages use overlapping windows, and the overlaps are averaged."""
    encoded = processor(image, words, boxes=[list(b) for b in boxes], truncation=True, max_length=WINDOW, stride=STRIDE,
                        return_overflowing_tokens=True, padding="max_length", return_tensors="pt")
    pixels = encoded["pixel_values"]
    if isinstance(pixels, list):
        pixels = torch.stack(pixels)
    weight = next(model.parameters())
    sums = torch.zeros(len(words), model.config.num_labels)
    counts = torch.zeros(len(words), 1)
    with torch.inference_mode():
        for w in range(encoded["input_ids"].shape[0]):
            logits = model(input_ids=encoded["input_ids"][w:w + 1].to(weight.device), bbox=encoded["bbox"][w:w + 1].to(weight.device),
                           attention_mask=encoded["attention_mask"][w:w + 1].to(weight.device),
                           pixel_values=pixels[min(w, len(pixels) - 1)][None].to(weight.device, weight.dtype)).logits
            chances = logits[0].float().softmax(-1).cpu()
            last = None
            for position, word in enumerate(encoded.word_ids(w)):
                if word is not None and word != last:  # The first piece of a word carries its label.
                    sums[word] += chances[position]
                    counts[word] += 1
                last = word
    return sums / counts.clamp(min=1)


def spans(probabilities, id2label: dict[int, str]) -> list[tuple[str, list[int], float]]:
    """Join B- and I- words into fields: (field, word positions, mean probability)."""
    result = []
    best, choice = probabilities.max(-1)
    for index, (chance, label_id) in enumerate(zip(best.tolist(), choice.tolist())):
        label = id2label[label_id]
        if label == "O":
            continue
        prefix, name = label.split("-", 1)
        if prefix == "I" and result and result[-1][0] == name and result[-1][1][-1] == index - 1:
            result[-1][1].append(index)
            result[-1][2].append(chance)
        else:
            result.append((name, [index], [chance]))
    return [(name, positions, sum(chances) / len(chances)) for name, positions, chances in result]


def extract(lines: list[Line], images: list) -> dict:
    from PIL import Image

    from .extraction import FIELD_NAMES, Found, normalise

    found: dict[str, Found] = {}
    id2label = _state.get("labels") or {int(k): v for k, v in _state["model"].config.id2label.items()}
    for page, image in enumerate(images):
        page_lines = [line for line in lines if line.page == page]
        words, boxes, owner = to_words(page_lines)
        if not words:
            continue
        if "adapter" in _state:
            chances = _state["encoder"].predict(_state["adapter"], Image.fromarray(image), words, boxes)
        else:
            chances = predict_words(_state["torch"], _state["processor"], _state["model"], Image.fromarray(image), words, boxes)
        for name, positions, confidence in spans(chances, id2label):
            name = name.lower()
            if name not in FIELD_NAMES:
                continue
            used = [page_lines[owner[i]] for i in positions]
            value = normalise(name, " ".join(words[i] for i in positions))
            confidence = round(min(confidence, min(line.score for line in used)), 4)
            if value and (name not in found or confidence > found[name].confidence):
                box = (min(x.box[0] for x in used), min(x.box[1] for x in used), max(x.box[2] for x in used), max(x.box[3] for x in used))
                found[name] = Found(value, confidence, "model", page, box)
    return found


def model_info() -> dict | None:
    """The scores saved by the training notebook, if a model is installed."""
    path = get_settings().model_dir / "metrics.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except json.JSONDecodeError:
        return None
