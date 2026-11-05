"""Отрисовка листов xlsx-отчёта в HTML, похожий на Excel (для скриншотов в README).

Это не Excel, а картинка содержимого файла: значения, форматы чисел, заливка и ширины
столбцов берутся из xlsx. Один HTML на лист.

    python tools/report_to_html.py demo/out/profit_....xlsx docs/html
"""

from __future__ import annotations

import html
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

CSS = """
body{margin:0;font-family:Calibri,'Segoe UI',Arial,sans-serif;font-size:14px;background:#fff;color:#000}
table{border-collapse:collapse;table-layout:fixed}
td,th{border:1px solid #d4d4d4;padding:2px 6px;height:22px;overflow:hidden;white-space:nowrap;
 text-overflow:ellipsis}
th{background:#f0f0f0;font-weight:normal;color:#444;text-align:center}
th.rn{width:34px}
td.num{text-align:right}
.tabs{display:flex;background:#e6e6e6;border-top:1px solid #bbb;padding:4px 8px;gap:2px}
.tab{padding:3px 14px;color:#333}.tab.on{background:#fff;color:#107c41;font-weight:bold;
 border-bottom:2px solid #107c41}
.title{background:#107c41;color:#fff;padding:6px 12px;font-size:13px}
"""


def fmt(value, number_format: str) -> tuple[str, bool]:
    """(текст, число ли). Форматы как в русской локали Excel."""
    if value is None:
        return "", False
    if isinstance(value, bool) or not isinstance(value, (int, float)) and not hasattr(
            value, "quantize"):
        return str(value), False
    v = float(value)
    if "%" in number_format:
        return f"{v * 100:.1f}%".replace(".", ","), True
    if "0.00" in number_format:
        return f"{v:,.2f}".replace(",", " ").replace(".", ","), True
    return f"{v:,.0f}".replace(",", " "), True


def render_sheet(wb, active: str, path: Path, file_title: str) -> tuple[int, int]:
    ws = wb[active]
    n_cols = ws.max_column
    widths = []
    for c in range(1, n_cols + 1):
        w = ws.column_dimensions[get_column_letter(c)].width or 10
        widths.append(int(w * 7.2))
    total_w = 34 + sum(widths)

    out = [f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>",
           f"<div class='title'>{html.escape(file_title)} — Excel</div>",
           f"<table style='width:{total_w}px'><colgroup><col style='width:34px'>"]
    out += [f"<col style='width:{w}px'>" for w in widths]
    out.append("</colgroup><tr><th class='rn'></th>")
    out += [f"<th>{get_column_letter(c)}</th>" for c in range(1, n_cols + 1)]
    out.append("</tr>")
    for r in range(1, ws.max_row + 1):
        out.append(f"<tr><th class='rn'>{r}</th>")
        for c in range(1, n_cols + 1):
            cell = ws.cell(row=r, column=c)
            text, is_num = fmt(cell.value, cell.number_format)
            style = []
            if cell.fill and cell.fill.fill_type == "solid":
                rgb = str(cell.fill.fgColor.rgb)[-6:]
                style.append(f"background:#{rgb}")
            if cell.font and cell.font.bold:
                style.append("font-weight:bold")
            color = cell.font.color.rgb if cell.font and cell.font.color is not None else None
            if isinstance(color, str) and len(color) == 8:  # тема/индекс цвета пропускаем
                style.append(f"color:#{color[-6:]}")
            cls = " class='num'" if is_num else ""
            out.append(f"<td{cls} style='{';'.join(style)}'>{html.escape(text)}</td>")
        out.append("</tr>")
    out.append("</table><div class='tabs'>")
    for name in wb.sheetnames:
        out.append(f"<span class='tab{' on' if name == active else ''}'>{html.escape(name)}</span>")
    out.append("</div></body></html>")
    path.write_text("".join(out), encoding="utf-8")
    return total_w + 4, ws.max_row * 23 + 90


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.mkdir(parents=True, exist_ok=True)
    book = load_workbook(src)
    for i, name in enumerate(book.sheetnames, 1):
        w, h = render_sheet(book, name, dst / f"{i}.html", src.name)
        print(f"{i}.html {w} {h}")
