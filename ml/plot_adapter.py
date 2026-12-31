"""Write a dependency-free SVG directly from the recorded epoch history."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
report = json.loads((ROOT / "ml/results/layout-adapter.json").read_text())
history = report["history"]
selected = report["selected_epoch"]


def panel(left, title, key, top, bottom, color):
    def x(epoch):
        return left + 344 * (epoch - 1) / (len(history) - 1)

    def y(value):
        return 236 - 155 * (value - bottom) / (top - bottom)

    points = " ".join(f"{x(d['epoch']):.2f},{y(d[key]):.2f}" for d in history)
    parts = [f'<text x="{left}" y="53" font-size="18" font-weight="600">{title}</text>']
    for i in range(5):
        value = bottom + i * (top - bottom) / 4
        parts.append(f'<path d="M{left} {y(value)}h344" stroke="#d8e2ee"/>')
        parts.append(f'<text x="{left - 9}" y="{y(value) + 4}" text-anchor="end">{value:.2f}</text>')
    for epoch in (1, 3, 6, 9, 12, 15, 18):
        parts.append(f'<text x="{x(epoch)}" y="258" text-anchor="middle">{epoch}</text>')
    parts.append(f'<path d="M{x(selected)} 76V236" stroke="#b36000" stroke-dasharray="4 3"/>')
    parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{points}"/>')
    for d in history:
        parts.append(f'<circle cx="{x(d["epoch"])}" cy="{y(d[key])}" r="3" fill="{color}"/>')
    return "".join(parts)


svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 316" role="img">
<title>Training loss and validation macro F1 over 18 epochs</title>
<rect width="920" height="316" rx="12" fill="#f5f9ff"/>
<g font-family="Segoe UI,Arial,sans-serif" font-size="13" fill="#103453">
{panel(70, "Training loss", "training_loss", 1.8, 0, "#00509e")}
{panel(520, "Validation field macro F1", "validation_macro_f1", 1, 0.6, "#007965")}
<text x="460" y="293" text-anchor="middle">Epoch   ·   Dashed line marks the selected checkpoint (epoch {selected})   ·   Synthetic GST invoices</text>
</g></svg>"""
(ROOT / "docs/layout-training.svg").write_text(svg, encoding="utf8")
