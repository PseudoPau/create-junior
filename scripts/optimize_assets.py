"""Lossless re-encoding of the existing illustration for the release build."""
from pathlib import Path
import sys
from PIL import Image

root = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]) / "static" / "modulor-sketch-v2.webp"
source = root / "web" / "modulor-sketch-v2.png"
with Image.open(source) as picture:
    picture.save(output, "WEBP", lossless=True, method=6)
print(f"Body illustration: {source.stat().st_size} -> {output.stat().st_size} bytes (lossless)")
