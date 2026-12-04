"""Lightweight vector drawing PDF for serverless demo exports, without Chromium."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path


def drawing_pdf(project: dict, package: dict) -> bytes:
    from reportlab.graphics import renderPDF
    from reportlab.lib.pagesizes import A3, A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas
    from svglib.svglib import svg2rlg
    from svglib.fonts import FontMap

    font = "JuniorSans"
    if font not in pdfmetrics.getRegisteredFontNames():
        filename = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "JuniorSans-Regular.ttf"
        pdfmetrics.registerFont(TTFont(font, str(filename)))
    class DrawingFontMap(FontMap):
        def find_font(self, font_name, weight='normal', style='normal'):
            return font, True

    font_map = DrawingFontMap()
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=A4, pageCompression=1)
    canvas.setTitle(f"Junior · v{project['revision']} · {project['name']}")
    width, height = A4
    cursor = height - 60

    def line(text, size=10):
        nonlocal cursor
        text = str(text)
        chunks, chunk = [], ""
        for char in text:
            if char == "\n" or pdfmetrics.stringWidth(chunk + char, font, size) > width - 100:
                chunks.append(chunk)
                chunk = "" if char == "\n" else char
            else:
                chunk += char
        chunks.append(chunk)
        for chunk in chunks:
            if cursor < 55:
                canvas.showPage()
                canvas.setPageSize(A4)
                cursor = height - 55
            canvas.setFont(font, size)
            canvas.drawString(50, cursor, chunk)
            cursor -= size + 7

    line("Junior · 加工资料", 20)
    line(project["name"], 14)
    line(f"版本 v{project['revision']} · {len(project['parts'])} 个板件 · {len(project['joints'])} 处连接")
    line("图纸、采购清单与装配资料均从这一版本派生。")
    line("图纸以标注尺寸为准；承载、稳定性与实际工艺仍需加工者复核。")
    line("采购与下料", 14)
    for part in package.get("cut_list", []):
        line(f"{part['name']} · {' × '.join(str(round(v, 2)) for v in part['stock_size_mm'])} mm · {part['quantity']} 件")
    line("五金", 14)
    for item in package.get("hardware", []):
        line(f"{item['name']} · {item['spec']} · {item['quantity']} 件")
    line("装配", 14)
    for i, step in enumerate(package.get("assembly_steps", []), 1):
        if cursor < 120:
            canvas.showPage()
            canvas.setPageSize(A4)
            cursor = height - 55
        line(f"{i}. {step.get('name') or step.get('joint_id')}")
        line(step.get("instruction", ""))
    canvas.showPage()
    for sheet in package.get("drawings", []):
        # Domain-generated SVG only. User references and URLs never enter this renderer.
        drawing = svg2rlg(BytesIO(sheet["svg"].encode("utf-8")), font_map=font_map)
        if drawing is None:
            raise ValueError("图纸无法生成 PDF。")
        page_width, page_height = landscape(A3)
        canvas.setPageSize((page_width, page_height))
        scale = min(page_width / drawing.width, page_height / drawing.height)
        canvas.saveState()
        canvas.translate((page_width - drawing.width * scale) / 2, (page_height - drawing.height * scale) / 2)
        canvas.scale(scale, scale)
        renderPDF.draw(drawing, canvas, 0, 0)
        canvas.restoreState()
        canvas.showPage()
    canvas.save()
    return stream.getvalue()
