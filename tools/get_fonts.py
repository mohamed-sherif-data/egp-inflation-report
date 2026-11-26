"""Download the Arabic web fonts used by the report and store them locally.

The report must work offline and must not look like a default browser page, so the
three families are embedded into the HTML as base64 woff2 at build time.

Fonts are SIL Open Font License 1.1 (Google Fonts). Run once:

    py -3.11 tools/get_fonts.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "fonts"

CSS_URL = (
    "https://fonts.googleapis.com/css2"
    "?family=Alexandria:wght@600;700"
    "&family=IBM+Plex+Sans+Arabic:wght@400;500;600"
    "&family=IBM+Plex+Mono:wght@400;600"
    "&display=swap"
)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# Subsets we actually need: Arabic text and Latin text/numbers.
KEEP_SUBSETS = {"arabic", "latin"}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def parse_css(css: str) -> list[dict]:
    blocks = re.findall(r"/\*\s*([a-z\-]+)\s*\*/\s*@font-face\s*\{(.*?)\}", css, re.S)
    faces = []
    for subset, body in blocks:
        if subset not in KEEP_SUBSETS:
            continue
        family = re.search(r"font-family:\s*'([^']+)'", body).group(1)
        weight = re.search(r"font-weight:\s*(\d+)", body).group(1)
        url = re.search(r"url\((https://[^)]+)\)", body).group(1)
        faces.append({"family": family, "weight": weight, "subset": subset, "url": url})
    return faces


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    css = fetch(CSS_URL).decode("utf-8")
    faces = parse_css(css)
    manifest = []
    for face in faces:
        slug = (
            face["family"].lower().replace(" ", "-")
            + f"-{face['weight']}-{face['subset']}.woff2"
        )
        target = OUT / slug
        if not target.exists():
            target.write_bytes(fetch(face["url"]))
        manifest.append(
            {
                "family": face["family"],
                "weight": int(face["weight"]),
                "subset": face["subset"],
                "file": slug,
                "bytes": target.stat().st_size,
            }
        )
        print(f"{slug:52} {target.stat().st_size / 1024:7.1f} KB")

    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n{len(manifest)} faces -> {OUT}")


if __name__ == "__main__":
    main()
