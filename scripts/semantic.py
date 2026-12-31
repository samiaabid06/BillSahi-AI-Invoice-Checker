from pathlib import Path
from urllib.request import urlretrieve

revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
folder = Path(__file__).resolve().parents[1] / "models" / "minilm"
folder.mkdir(exist_ok=True)
for asset in ["tokenizer.json", "onnx/model_quint8_avx2.onnx"]:
    target = folder / Path(asset).name
    if not target.exists():
        temp = target.with_suffix(".part")
        urlretrieve(f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{revision}/{asset}", temp)
        temp.replace(target)
