"""Turn each dataset into the same simple format.

One example is a dictionary: id, source, layout, split, image (path), words, boxes (0-1000) and tags.
All words of one text line share the box of that line, exactly as in the web app.
"""
import csv
import hashlib
import json
import random
import re
import shutil
import statistics
import subprocess
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.services.extraction import AMOUNT_FIELDS
from app.services.formats import parse_amount, parse_date

from .gst_generator import FONT_DIR, LAYOUTS, draw, random_bill, scan
from .labels import IGNORE

FATURA_URL = "https://zenodo.org/records/10371464/files/FATURA2.zip?download=1"
FATURA_MD5 = "4c9404462f22c5241eb1a290a02eb2a2"
MIDD_URL = "https://zenodo.org/records/5113009/files/IOB.rar?download=1"
MIDD_MD5 = "e10bbe1e50a10af5b465d3accf80bce0"


# ---------------------------------------------------------------- shared helpers

def download(url: str, path: Path, md5: str) -> Path:
    def digest() -> str:
        h = hashlib.md5()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    if not path.exists() or digest() != md5:
        path.parent.mkdir(parents=True, exist_ok=True)
        print("Downloading", path.name)
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BillSahi"})
        with urllib.request.urlopen(request) as source, open(path, "wb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
        if digest() != md5:
            raise RuntimeError(f"{path.name} did not download completely. Run this cell again.")
    return path


def value_tags(name: str, words: list[str]) -> list[str]:
    """Label only the value in a text such as 'Date: 12 Dec 2024'. The word 'Date:' stays 'O'."""
    field = name.lower()
    if field == "invoice_date":
        keep = next(((i, j) for i in range(len(words)) for j in range(len(words), i, -1)
                     if re.match(r"\W*(\d|[A-Za-z]{3,9}$)", words[i]) and parse_date(" ".join(words[i:j]))
                     and not (words[i].isalpha() and not parse_date(f"1 {words[i]} 2024"))), None)
        chosen = set(range(*keep)) if keep else set()
    elif field in AMOUNT_FIELDS:
        numbers = [i for i, w in enumerate(words) if re.search(r"\d", w) and parse_amount(re.sub(r"[^\d.,()-]", "", w)) is not None and "%" not in w]
        chosen = {numbers[-1]} if numbers else set()
    elif field in ("invoice_number", "vendor_gstin", "buyer_gstin"):
        numbers = [i for i, w in enumerate(words) if re.search(r"\d", w)]
        chosen = {numbers[0]} if numbers else set()
    else:
        start = next((i + 1 for i, w in enumerate(words[:3]) if w.endswith(":")), 0)
        chosen = set(range(start, len(words)))
    if not chosen:
        return [IGNORE] * len(words)
    first = min(chosen)
    return [("B-" if i == first else "I-") + name if i in chosen else "O" for i in range(len(words))]


def scale(box, width: int, height: int) -> list[int]:
    x0, y0, x1, y1 = box
    values = [1000 * x0 / width, 1000 * y0 / height, 1000 * x1 / width, 1000 * y1 / height]
    return [min(1000, max(0, round(v))) for v in values]


def save(examples: list[dict], folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{name}.jsonl", "w", encoding="utf-8") as f:
        for e in examples:
            assert len(e["words"]) == len(e["boxes"]) == len(e["tags"]) and e["words"], e["id"]
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    splits = Counter(e["split"] for e in examples)
    layouts = {s: len({e["layout"] for e in examples if e["split"] == s}) for s in splits}
    print(f"{name}: " + ", ".join(f"{s} {n} ({layouts[s]} layouts)" for s, n in sorted(splits.items())))


def load(folder: Path, names, split: str) -> list[dict]:
    examples = []
    for name in names:
        path = folder / f"{name}.jsonl"
        if not path.exists():
            print(f"{name} was not prepared, so it is not used.")
            continue
        with open(path, encoding="utf-8") as f:
            examples += [e for e in map(json.loads, f) if e["split"] == split]
    return examples


# ---------------------------------------------------------------- FATURA (generated, 50 layouts)

FATURA_MAP = {"SELLER_NAME": "VENDOR_NAME", "NUMBER": "INVOICE_NUMBER", "DATE": "INVOICE_DATE", "SUB_TOTAL": "TAXABLE_AMOUNT", "TOTAL": "TOTAL"}
_FATURA_NAME = re.compile(r"template[_ -]?([0-9]+)[_ -]+instance[_ -]?([0-9]+)", re.I)


def _numbers(x) -> list[float]:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return [float(x)]
    return [n for item in x for n in _numbers(item)] if isinstance(x, (list, tuple)) else []


def _text(x) -> str:
    if isinstance(x, dict):
        x = list(x.values())
    if isinstance(x, (list, tuple)):
        return " ".join(t for t in map(_text, x) if t)
    return "" if x is None else str(x)


def fatura_regions(data) -> list[tuple[str, str, list[float]]]:
    """Read the original FATURA label format: {field: {"bbox": ..., "text": ...}}."""
    regions = []
    for name, value in data.items() if isinstance(data, dict) else ():
        for item in value if isinstance(value, list) else [value]:
            keys = {k.lower(): k for k in item} if isinstance(item, dict) else {}
            n = _numbers(item[keys["bbox"]]) if "bbox" in keys else []
            if len(n) >= 4 and len(n) % 2 == 0:
                label = re.sub(r"[^A-Z0-9]+", "_", str(name).upper()).strip("_")
                text = " ".join(_text(item.get(keys.get("text"))).split())
                regions.append((label, text, [min(n[0::2]), min(n[1::2]), max(n[0::2]), max(n[1::2])]))
    return regions


def _ink(images: dict, labels: dict, keys: list, flip: bool) -> float:
    """How much ink is inside the label boxes. The right direction of the page has more."""
    import numpy as np

    scores = []
    for key in keys:
        page = np.asarray(Image.open(images[key]).convert("L"), dtype=float)
        ink = np.abs(page - np.median(page)) > 60
        for label, _, (x0, y0, x1, y1) in fatura_regions(json.loads(labels[key].read_text(encoding="utf-8"))):
            if label in FATURA_MAP:
                a, b = (page.shape[0] - y1, page.shape[0] - y0) if flip else (y0, y1)
                crop = ink[int(max(0, a)):int(max(0, b)), int(max(0, x0)):int(max(0, x1))]
                scores.append(crop.mean() if crop.size else 0.0)
    return float(np.mean(scores)) if scores else 0.0


def prepare_fatura(raw: Path, out: Path, per_template: int = 50, seed: int = 42) -> list[dict]:
    files = defaultdict(list)
    for p in raw.rglob("*"):
        if p.is_file() and (m := _FATURA_NAME.search(p.stem)):
            files[p.parent].append(((int(m[1]), int(m[2])), p))
    label_folder = next((f for f, ps in sorted(files.items()) if ps[0][1].suffix.lower() == ".json"
                         and any(r[0] in FATURA_MAP for r in fatura_regions(json.loads(ps[0][1].read_text(encoding="utf-8"))))), None)
    image_folders = [f for f, ps in files.items() if ps[0][1].suffix.lower() in (".jpg", ".jpeg", ".png")]
    if not label_folder or not image_folders:
        found = "\n".join(f"  {f.relative_to(raw)}: {len(ps)} files, such as {ps[0][1].name}" for f, ps in sorted(files.items()))
        raise RuntimeError(f"The FATURA folders are different from what this code expects. Found:\n{found or '  nothing'}")
    image_folder = sorted(image_folders, key=lambda f: ("color" not in f.name.lower() and "colour" not in f.name.lower(), str(f)))[0]
    images, labels = dict(files[image_folder]), dict(files[label_folder])
    keys = sorted(images.keys() & labels.keys())
    rng = random.Random(seed)
    sample = rng.sample(keys, min(40, len(keys)))
    flip = _ink(images, labels, sample, True) > _ink(images, labels, sample, False)

    templates = sorted({k[0] for k in keys})
    rng.shuffle(templates)
    held = max(1, len(templates) // 10)
    split_of = {t: "test" if i < held else "val" if i < 2 * held else "train" for i, t in enumerate(templates)}
    by_template = defaultdict(list)
    for key in keys:
        by_template[key[0]].append(key)
    (out / "images").mkdir(parents=True, exist_ok=True)
    examples = []
    for template, members in sorted(by_template.items()):
        for key in rng.sample(members, min(per_template, len(members))):
            with Image.open(images[key]) as im:
                width, height = im.size
            regions = fatura_regions(json.loads(labels[key].read_text(encoding="utf-8")))
            if flip:
                regions = [(a, t, [x0, height - y1, x1, height - y0]) for a, t, (x0, y0, x1, y1) in regions]
            words, boxes, tags = [], [], []
            single = [r[2][3] - r[2][1] for r in regions if r[0] in FATURA_MAP] or [20]
            line_height = max(6.0, statistics.median(single))
            for label, text, box in sorted(regions, key=lambda r: (r[2][1], r[2][0])):
                parts = text.split()
                if not parts:
                    continue
                # Long blocks such as addresses are cut into lines, because OCR also gives lines.
                rows = 1 if label in FATURA_MAP else min(len(parts), max(1, round((box[3] - box[1]) / line_height)))
                step = -(-len(parts) // rows)
                part_tags = value_tags(FATURA_MAP[label], parts) if label in FATURA_MAP else ["O"] * len(parts)
                for r in range(rows):
                    chunk = parts[r * step:(r + 1) * step]
                    y0 = box[1] + (box[3] - box[1]) * r / rows
                    words += chunk
                    boxes += [scale((box[0], y0, box[2], y0 + (box[3] - box[1]) / rows), width, height)] * len(chunk)
                    tags += part_tags[r * step:(r + 1) * step]
            if words:
                name = f"fatura-{key[0]}-{key[1]}.jpg"
                shutil.copy(images[key], out / "images" / name)
                examples.append(dict(id=name[:-4], source="fatura", layout=f"fatura-{template}", split=split_of[template],
                                     image=f"images/{name}", words=words, boxes=boxes, tags=tags))
    save(examples, out, "fatura")
    return examples


# ---------------------------------------------------------------- SROIE (real scanned receipts)

SROIE_MAP = {"COMPANY": "VENDOR_NAME", "DATE": "INVOICE_DATE", "TOTAL": "TOTAL"}


def prepare_sroie(dataset, out: Path, seed: int = 42) -> list[dict]:
    """dataset = load_dataset("mp-02/sroie"). It has the images, words, boxes and labels."""
    names = dataset["train"].features["ner_tags"]
    names = getattr(names, "feature", names).names
    train_ids = list(range(len(dataset["train"])))
    random.Random(seed).shuffle(train_ids)
    val_ids = set(train_ids[:max(1, len(train_ids) // 10)])
    # Boxes may be in pixels or already on a 0-1000 scale. Pixel boxes of real scans go above 1000.
    pixels = max((v for b in dataset["test"].select(range(min(80, len(dataset["test"]))))["bboxes"] for box in b for v in box), default=0) > 1000
    (out / "images").mkdir(parents=True, exist_ok=True)
    examples = []
    for part in ("train", "test"):
        for i, row in enumerate(dataset[part]):
            image = row["image"].convert("RGB")
            words, boxes, tags, last = [], [], [], None
            for text, box, tag in zip(row["words"], row["bboxes"], row["ner_tags"]):
                name = SROIE_MAP.get(names[tag].split("-")[-1])
                box = scale(box, *image.size) if pixels else [min(1000, max(0, int(v))) for v in box]
                for word in text.split():
                    words.append(word)
                    boxes.append(box)
                    tags.append("O" if name is None else ("I-" if last == name else "B-") + name)
                    last = name
            if not words:
                continue
            image.thumbnail((1000, 1400))
            name = f"sroie-{part}-{i}.jpg"
            image.save(out / "images" / name, quality=88)
            examples.append(dict(id=name[:-4], source="sroie", layout="sroie", split="test" if part == "test" else "val" if i in val_ids else "train",
                                 image=f"images/{name}", words=words, boxes=boxes, tags=tags))
    save(examples, out, "sroie")
    return examples


# ---------------------------------------------------------------- CORD v2 (real receipt photos, optional)

def prepare_cord(dataset, out: Path) -> list[dict]:
    """dataset = load_dataset("naver-clova-ix/cord-v2"). Only the total matches our fields."""
    (out / "images").mkdir(parents=True, exist_ok=True)
    examples = []
    for part, split in (("train", "train"), ("validation", "val"), ("test", "test")):
        for i, row in enumerate(dataset[part]):
            truth, image = json.loads(row["ground_truth"]), row["image"].convert("RGB")
            words, boxes, tags = [], [], []
            for line in truth["valid_line"]:
                parts = [w for w in line["words"] if w["text"].strip()]
                if not parts:
                    continue
                xs = [w["quad"][k] for w in parts for k in ("x1", "x2", "x3", "x4")]
                ys = [w["quad"][k] for w in parts for k in ("y1", "y2", "y3", "y4")]
                box, started = scale((min(xs), min(ys), max(xs), max(ys)), *image.size), False
                for w in parts:
                    value = line["category"] == "total.total_price" and not w.get("is_key")
                    for word in w["text"].split():
                        words.append(word)
                        boxes.append(box)
                        tags.append(("I-TOTAL" if started else "B-TOTAL") if value else "O")
                        started = started or value
            if words:
                image.thumbnail((1000, 1400))
                name = f"cord-{split}-{i}.jpg"
                image.save(out / "images" / name, quality=88)
                examples.append(dict(id=name[:-4], source="cord", layout="cord", split=split, image=f"images/{name}", words=words, boxes=boxes, tags=tags))
    save(examples, out, "cord")
    return examples


# ---------------------------------------------------------------- MIDD (real GST invoice text, without images)

MIDD_MAP = {"SUPP_N": "VENDOR_NAME", "SUPP_G": "VENDOR_GSTIN", "BUY_N": "BUYER_NAME", "BUY_G": "BUYER_GSTIN",
            "INV_NO": "INVOICE_NUMBER", "INV_DT": "INVOICE_DATE", "GT_AMT": "TOTAL"}


def unpack_rar(path: Path, folder: Path) -> Path:
    if not folder.exists():
        folder.mkdir(parents=True)
        for command in (["unrar", "x", "-o+", str(path), str(folder) + "/"], ["7z", "x", "-y", f"-o{folder}", str(path)], ["bsdtar", "-xf", str(path), "-C", str(folder)]):
            if shutil.which(command[0]) and subprocess.run(command, capture_output=True).returncode == 0:
                return folder
        shutil.rmtree(folder)
        raise RuntimeError("IOB.rar could not be opened. In Colab, run: !apt-get install -y unrar")
    return folder


def _midd_documents(path: Path) -> list[list[tuple[str, str]]]:
    """Two columns: the word and its IOB label. An empty row starts a new document."""
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    delimiter = "\t" if text[:2000].count("\t") > text[:2000].count(",") else ","
    documents, current = [], []
    for row in csv.reader(text.splitlines(), delimiter=delimiter):
        cells = [c.strip() for c in row]
        if not any(cells):
            if current:
                documents.append(current)
            current = []
        elif len(cells) >= 2 and cells[-2] and cells[-1]:
            current.append((cells[-2], cells[-1]))
    return documents + ([current] if current else [])


def _midd_label(tag: str) -> tuple[str, str | None]:
    match = re.match(r"^([BIESbies])[-_ ](.+)$", tag)
    prefix, name = (match[1].upper(), match[2]) if match else ("", tag)
    return prefix, MIDD_MAP.get(re.sub(r"[^A-Z]+", "_", name.upper()).strip("_"))


def prepare_midd(folder: Path, out: Path, seed: int = 42) -> list[dict]:
    """MIDD gives the real text of 630 GST invoices, but no images and no positions.

    The words are printed on plain pages in their reading order. The model learns real Indian invoice
    wording from them. It does not learn real page layouts or scan noise from this dataset.
    """
    documents = []
    for path in sorted(p for p in folder.rglob("*") if p.suffix.lower() in (".csv", ".txt", ".tsv", ".iob")):
        for n, rows in enumerate(_midd_documents(path)):
            labels = [_midd_label(tag) for _, tag in rows]
            if any(name for _, name in labels):
                documents.append((path, n, rows, labels))
    if not documents:
        some = "\n".join(f"  {p.relative_to(folder)}" for p in list(folder.rglob("*"))[:15])
        raise RuntimeError(f"No MIDD labels were found. The archive holds:\n{some}\nOpen one file and compare its label names with MIDD_MAP.")

    parents = {d[0].parent for d in documents}
    groups = defaultdict(list)
    for document in documents:
        path, _, rows, labels = document
        if len(parents) > 1:
            key = str(path.parent.relative_to(folder))
        else:  # One folder for everything: bills of the same supplier share a layout.
            key = "".join(w for (w, _), (_, name) in zip(rows, labels) if name == "VENDOR_GSTIN")[:15] or "unknown"
        groups[key].append(document)
    # The second-largest group is kept for the final test, so that enough bills remain for training.
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    test_group = order[1] if len(order) > 1 else None
    if test_group is None:
        print("Only one MIDD layout was found, so MIDD has no unseen-layout test.")

    rng = random.Random(seed)
    font = ImageFont.truetype(str(FONT_DIR / "IBMPlexSans-Regular.ttf"), 17)
    (out / "images").mkdir(parents=True, exist_ok=True)
    examples = []
    for key, members in groups.items():
        for path, n, rows, labels in members:
            page = Image.new("RGB", (900, 1270), "white")
            pen = ImageDraw.Draw(page)
            words, boxes, tags, last, y = [], [], [], None, 30
            position = 0
            while position < len(rows) and y < 1240:
                chunk = rows[position:position + rng.randint(4, 8)]
                text = " ".join(w for w, _ in chunk)
                x = rng.choice((40, 40, 60, 300))
                pen.text((x, y), text, font=font, fill="#1b1b1b")
                box = scale(pen.textbbox((x, y), text, font=font), *page.size)
                for (word, _), (prefix, name) in zip(chunk, labels[position:position + len(chunk)]):
                    for piece in word.split():
                        words.append(piece)
                        boxes.append(box)
                        tags.append("O" if name is None else ("I-" if last == name and prefix != "B" else "B-") + name)
                        last = name
                position += len(chunk)
                y += 24
            name = f"midd-{len(examples)}.png"
            page.save(out / "images" / name)
            split = "test" if key == test_group else "val" if rng.random() < 0.1 else "train"
            examples.append(dict(id=name[:-4], source="midd", layout=f"midd-{order.index(key)}", split=split, image=f"images/{name}", words=words, boxes=boxes, tags=tags))
    save(examples, out, "midd")
    return examples


# ---------------------------------------------------------------- our own generated GST invoices

def prepare_gst(out: Path, count: int = 800, seed: int = 42) -> list[dict]:
    """Covers the fields that no public dataset labels: buyer GSTIN, CGST, SGST and IGST."""
    rng = random.Random(seed)
    (out / "images").mkdir(parents=True, exist_ok=True)
    examples = []
    for i in range(count):
        bill = random_bill(rng, i % LAYOUTS)
        drawn = draw(bill, seed + i)
        image = scan(drawn.image, seed + i, rng.uniform(0.2, 1.0), turn=False)
        words, boxes, tags = [], [], []
        for text, box, name in drawn.segments:
            for k, word in enumerate(text.split()):
                words.append(word)
                boxes.append(scale(box, *drawn.image.size))
                tags.append("O" if name is None else ("B-" if k == 0 else "I-") + name.upper())
        if "TOTAL" in {t[2:] for t in tags}:  # Keep "Rs." outside the total.
            tags = ["O" if w == "Rs." else ("B-" + t[2:] if j and words[j - 1] == "Rs." and t != "O" else t) for j, (w, t) in enumerate(zip(words, tags))]
        image.thumbnail((1000, 1400))
        name = f"gst-{i}.jpg"
        image.save(out / "images" / name, quality=85)
        split = {LAYOUTS - 1: "test", LAYOUTS - 2: "val"}.get(bill.layout, "train")
        examples.append(dict(id=f"gst-{i}", source="gst", layout=f"gst-{bill.layout}", split=split, image=f"images/{name}", words=words, boxes=boxes, tags=tags))
    save(examples, out, "gst")
    return examples
