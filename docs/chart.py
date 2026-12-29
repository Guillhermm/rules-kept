"""Draws docs/commit-length.svg from docs/data.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
data = json.loads((HERE / "data.json").read_text())
INK, SOFT, MONTH, PROJECT = "#1a1a1a", "#5c5c5c", "#8a8f98", "#b4451f"
BASE, SCALE = 372, 3.4


def rate(row):
    return round(100 * row[2] / row[1])


def text(x, y, value, size=15, fill=INK, anchor="start", weight=400):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{value}</text>'


def bar(x, y, width, height, fill):
    return f'<rect x="{x}" y="{y:.0f}" width="{width:.0f}" height="{height:.0f}" rx="3" fill="{fill}"/>'


out = [text(32, 44, "It looks like the rule wore off", 20, weight=600), text(32, 68, "All projects, by month", fill=SOFT),
       text(440, 44, "It depends on the project", 20, weight=600), text(440, 68, "December only, same rule, same wording", fill=SOFT)]
for i, row in enumerate(data["months"]):
    x, height = 36 + i * 70, rate(row) * SCALE
    out += [bar(x, BASE - height, 50, height, MONTH), text(x + 25, round(BASE - height - 9), f"{rate(row)}%", 16, anchor="middle", weight=600),
            text(x + 25, BASE + 22, row[0], fill=SOFT, anchor="middle")]
out.append(f'<path d="M32 {BASE}h342" stroke="#c9c9c9"/>')
for i, row in enumerate(data["december"]):
    y, width = 88 + i * 33, rate(row) * 2.4
    out += [text(584, y + 17, row[0], anchor="end"), bar(596, y, width, 23, PROJECT), text(round(604 + width), y + 17, f"{rate(row)}%", weight=600)]
out.append(text(32, 428, "Share of commit subjects over 72 characters. Projects with at least 20 commits in December 2026.", 14, SOFT))
label = "Two charts. By month the share of long commit subjects grows from 5% to 45%. In December it ranges from 4% to 74% by project."
(HERE / "commit-length.svg").write_text(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 450" role="img" aria-label="{label}" font-family="system-ui, -apple-system, Segoe UI, sans-serif">'
    f'<rect width="840" height="450" rx="8" fill="#fff"/>{"".join(out)}</svg>\n')
