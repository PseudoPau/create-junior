"""Render representative public PDF pages and verify Chinese text survives export."""
from pathlib import Path
import pypdfium2 as pdfium

from app.workbench.demo import studio_chair
from app.workbench.engine import build_package
from app.workbench.vector_pdf import drawing_pdf

output = Path('/private/tmp/junior-release-qa')
output.mkdir(parents=True, exist_ok=True)
project = studio_chair().model_dump(mode='json')
content = drawing_pdf(project, build_package(project))
(output / 'studio-font-check.pdf').write_bytes(content)
with pdfium.PdfDocument(content) as document:
    for index in (0, 3, len(document) - 1):
        page = document[index]
        text = page.get_textpage()
        value = text.get_text_bounded()
        assert '\ufffd' not in value
        if index == 0:
            assert '加工资料' in value and '榫接木椅' in value and 'Ø8' in value, value
        else:
            assert any('\u4e00' <= char <= '\u9fff' for char in value), value
        page.render(scale=1.3).to_pil().save(output / f'studio-verified-{index+1}.png')
        text.close()
        page.close()
print(f'Verified {len(content)} PDF bytes; representative page PNGs in {output}')
