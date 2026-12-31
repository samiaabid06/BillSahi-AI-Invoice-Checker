"""Download the pinned Microsoft LayoutLMv3 base snapshot, for non-commercial use."""

from pathlib import Path
import hashlib
from urllib.request import urlopen
import shutil

REVISION = "cfbbbff0762e6aab37086fdd4739ad14fe7d5db4"
DIGEST = "3c6bd09290e28867c32adf634a6b36574ff43a9e53539633f5ac540015ac2baf"
BASE = Path(__file__).resolve().parents[1] / "models" / "layoutlmv3-base"


def fetch():
    BASE.mkdir(parents=True, exist_ok=True)
    for name in (
        "config.json",
        "merges.txt",
        "vocab.json",
        "tokenizer_config.json",
        "preprocessor_config.json",
        "model.safetensors",
    ):
        target = BASE / name
        if not target.exists():
            print("Downloading", name, flush=True)
            temp = target.with_suffix(".part")
            with (
                urlopen(
                    f"https://huggingface.co/microsoft/layoutlmv3-base/resolve/{REVISION}/{name}", timeout=120
                ) as src,
                temp.open("wb") as dst,
            ):
                shutil.copyfileobj(src, dst, 1024 * 1024)
            temp.replace(target)
        if name == "model.safetensors":
            with target.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
                    raise ValueError("Unexpected LayoutLMv3 weights. Check local file.")
            print("Verified base weights.")


if __name__ == "__main__":
    fetch()
