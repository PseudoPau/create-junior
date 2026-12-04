"""Regenerate the OFL-licensed, static PDF font from the official Google Fonts face.

uv run --extra dev --extra public --with fonttools python scripts/prepare_pdf_font.py
This is a maintainer utility; normal builds use the checked-in font asset.
"""
from pathlib import Path
from io import BytesIO
from urllib.request import urlopen
import hashlib
import sys

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools import subset

root = Path(__file__).resolve().parents[1]
output = root / "assets" / "fonts"
output.mkdir(parents=True, exist_ok=True)
upstream = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/"
if len(sys.argv) > 1:
    raw = Path(sys.argv[1]).read_bytes()
else:
    with urlopen(upstream + "NotoSansSC%5Bwght%5D.ttf", timeout=120) as response:
        raw = response.read()
font = instantiateVariableFont(TTFont(BytesIO(raw)), {"wght": 400}, inplace=True)
options = subset.Options()
options.retain_gids = True
subsetter = subset.Subsetter(options=options)
subsetter.populate(unicodes=list(range(0x20, 0xA000)) + list(range(0xF900, 0xFB00)))
subsetter.subset(font)
for record in font["name"].names:
    if record.nameID in {1, 2, 3, 4, 6, 16, 17}:
        name = "Regular" if record.nameID in {2, 17} else "JuniorSans-Regular" if record.nameID == 6 else "Junior Sans"
        record.string = name.encode(record.getEncoding(), errors="replace")
target = output / "JuniorSans-Regular.ttf"
font.save(target)
with urlopen(upstream + "OFL.txt", timeout=30) as response:
    (output / "OFL.txt").write_bytes(response.read())
print(f"PDF font: {len(raw)} -> {target.stat().st_size} bytes; upstream SHA256 {hashlib.sha256(raw).hexdigest()}")
