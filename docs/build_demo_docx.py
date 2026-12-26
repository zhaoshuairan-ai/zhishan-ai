from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "DEMO_SCRIPT_8MIN.md"
OUTPUT = ROOT / "docs" / "智膳AI_8分钟演示发言稿.docx"

GREEN = "0B7A5F"
GREEN_DARK = "123B32"
GREEN_SOFT = "EAF7F1"
GREEN_LINE = "CFE8DD"
INK = "172622"
GRAY = "5F746D"
LIGHT_GRAY = "F5F8F6"
AMBER = "B26A00"
FONT = "微软雅黑"


def set_run_font(run, size=11.5, bold=False, color=INK, italic=False):
    run.font.name = FONT
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), FONT)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def shade_paragraph(paragraph, fill, left_border=True):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)
    if left_border:
        p_bdr = OxmlElement("w:pBdr")
        left = OxmlElement("w:left")
        left.set(qn("w:val"), "single")
        left.set(qn("w:sz"), "18")
        left.set(qn("w:space"), "8")
        left.set(qn("w:color"), GREEN)
        p_bdr.append(left)
        p_pr.append(p_bdr)


def shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=90, bottom=90, left=120, right=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for tag, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = tc_mar.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_text(cell, text, size=9.5, bold=False, color=INK, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def set_table_grid(table, widths_cm):
    """Set both cell widths and tblGrid so Word/LibreOffice honor the layout."""
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid = table._tbl.tblGrid
    for idx, grid_col in enumerate(grid.gridCol_lst):
        if idx < len(widths_cm):
            grid_col.set(qn("w:w"), str(int(widths_cm[idx] / 2.54 * 1440)))


def add_bottom_border(paragraph, color=GREEN_LINE, size=8, space=4):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), str(space))
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    set_run_font(run, 9, color=GRAY)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_text = OxmlElement("w:t")
    fld_text.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_text)
    run._r.append(fld_end)
    run2 = paragraph.add_run(" 页")
    set_run_font(run2, 9, color=GRAY)


def add_heading(document, text, level=1):
    p = document.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    if level == 1:
        set_run_font(run, 15, bold=True, color=GREEN_DARK)
    else:
        set_run_font(run, 12.5, bold=True, color=GREEN)
    return p


def add_body(document, text, size=11.5, space_after=7, indent=True, color=INK):
    p = document.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    if indent:
        pf.first_line_indent = Cm(0.74)
    run = p.add_run(text.strip())
    set_run_font(run, size=size, color=color)
    return p


def add_stage(document, text):
    p = document.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.2)
    pf.right_indent = Cm(0.2)
    pf.space_before = Pt(2)
    pf.space_after = Pt(8)
    pf.line_spacing = 1.25
    shade_paragraph(p, GREEN_SOFT)
    run = p.add_run("画面提示（不念）  ")
    set_run_font(run, 9, bold=True, color=GREEN)
    run2 = p.add_run(text)
    set_run_font(run2, 9.5, italic=True, color=GRAY)
    return p


def add_bullet(document, text, numbered=False):
    p = document.add_paragraph(style="List Number" if numbered else "List Bullet")
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.35
    run = p.add_run(text)
    set_run_font(run, 10.5, color=INK)
    return p


def parse_sections():
    text = SOURCE.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", text)[1:]
    sections = []
    for part in parts:
        lines = part.splitlines()
        heading = lines[0].strip()
        body = "\n".join(lines[1:])
        spoken_match = re.search(r"【口播】\s*\n(.*?)(?=\n---|\Z)", body, re.S)
        if spoken_match:
            stage = "\n".join(
                line.strip().replace("【画面】", "").strip()
                for line in body.splitlines()
                if line.strip().startswith("【画面】")
            )
            spoken = spoken_match.group(1).strip()
            spoken = "\n".join(
                line.strip().lstrip("> ").strip()
                for line in spoken.splitlines()
            ).strip()
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", spoken) if p.strip()]
            sections.append({"heading": heading, "stage": stage, "paragraphs": paragraphs})
        elif heading == "录屏前准备":
            bullets = [
                line.strip()[2:].strip()
                for line in body.splitlines()
                if line.strip().startswith("- ")
            ]
            sections.append({"heading": heading, "bullets": bullets})
        elif heading.startswith("时间不够"):
            items = []
            tail = []
            for line in body.splitlines():
                stripped = line.strip()
                if re.match(r"^\d+\.\s", stripped):
                    items.append(re.sub(r"^\d+\.\s*", "", stripped))
                elif stripped and not stripped.startswith("如果") and not stripped.startswith("按以下"):
                    tail.append(stripped)
            sections.append({"heading": heading, "items": items, "tail": tail})
    return sections


def build():
    sections = parse_sections()
    script_sections = [s for s in sections if s.get("paragraphs")]
    prep = next((s for s in sections if s["heading"] == "录屏前准备"), None)
    compress = next((s for s in sections if s["heading"].startswith("时间不够")), None)

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(0.9)
    section.footer_distance = Cm(0.9)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.font.size = Pt(11.5)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = header.add_run("智膳 AI · 8 分钟演示发言稿")
    set_run_font(hr, 8.5, color=GRAY)
    add_bottom_border(header, color=GREEN_LINE, size=4, space=2)

    footer = section.footer.paragraphs[0]
    add_page_number(footer)

    # ---------------- Cover ----------------
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(34)

    eyebrow = doc.add_paragraph()
    eyebrow.paragraph_format.space_after = Pt(10)
    er = eyebrow.add_run("比赛演示视频 · 发言稿")
    set_run_font(er, 10.5, bold=True, color=GREEN)
    er.font.all_caps = False

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(2)
    tr = title.add_run("智膳 AI")
    set_run_font(tr, 34, bold=True, color=GREEN_DARK)

    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(8)
    sr = subtitle.add_run("全场景健康膳食管家")
    set_run_font(sr, 18, bold=False, color=GREEN)

    tagline = doc.add_paragraph()
    tagline.paragraph_format.space_after = Pt(22)
    tar = tagline.add_run("从一张照片，到一顿能执行的饭")
    set_run_font(tar, 12, color=GRAY)

    rule = doc.add_paragraph()
    rule.paragraph_format.space_after = Pt(10)
    add_bottom_border(rule, color=GREEN, size=12, space=1)

    meta = doc.add_paragraph()
    meta.paragraph_format.space_after = Pt(20)
    mr = meta.add_run("建议时长 8 分钟   ｜   口播约 1750 字   ｜   语速 235—245 字/分钟")
    set_run_font(mr, 10.5, color=GRAY)

    # Three cards
    cards = doc.add_table(rows=1, cols=3)
    cards.alignment = WD_TABLE_ALIGNMENT.CENTER
    cards.autofit = False
    card_data = [
        ("C 端闭环", "约 5 分钟", "识别 → 画像 → 配餐"),
        ("企业供应链", "约 1 分钟", "门店码 → 三端协同"),
        ("后台与架构", "约 2 分钟", "审核 → 可信设计"),
    ]
    for idx, (top, time_text, bottom) in enumerate(card_data):
        cell = cards.rows[0].cells[idx]
        cell.width = Cm(5.3)
        shade_cell(cell, GREEN_SOFT if idx == 0 else LIGHT_GRAY)
        set_cell_margins(cell, top=180, bottom=180, left=180, right=180)
        cell.text = ""
        p1 = cell.paragraphs[0]
        p1.paragraph_format.space_after = Pt(2)
        r1 = p1.add_run(top)
        set_run_font(r1, 11.5, bold=True, color=GREEN_DARK)
        p2 = cell.add_paragraph()
        p2.paragraph_format.space_after = Pt(2)
        r2 = p2.add_run(time_text)
        set_run_font(r2, 10, bold=True, color=AMBER)
        p3 = cell.add_paragraph()
        p3.paragraph_format.space_after = Pt(0)
        r3 = p3.add_run(bottom)
        set_run_font(r3, 9, color=GRAY)
    set_table_grid(cards, [5.53, 5.53, 5.53])

    doc.add_paragraph()
    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(22)
    nr = note.add_run(
        "说明：灰绿色块内为画面与操作提示，不需要念出；正文为口播内容。"
        "文中的演示数字以录制时页面实际显示为准。"
    )
    set_run_font(nr, 9, italic=True, color=GRAY)

    doc.add_page_break()

    # ---------------- Usage + timeline ----------------
    add_heading(doc, "使用说明", 1)
    add_body(doc, "这份稿子按“C 端闭环 5 分钟 + 企业供应链 1 分钟 + 后台与架构 2 分钟”组织，适合 8 分钟演示视频。录制时可以先把画面操作录好，再按稿配音；也可以现场一边操作一边讲。", indent=False)
    add_body(doc, "语速建议保持在 235—245 字/分钟，不要赶。遇到上传、页面加载等等待，用一句过渡话自然带过，或后期剪掉等待片段。", indent=False)
    add_body(doc, "如果实际录制超过 8 分 30 秒，优先压缩智库段和企业供应链段，不要删识别、画像、配餐、后台审核这四个闭环环节。", indent=False)

    add_heading(doc, "时间轴", 1)
    timeline = [
        ("0:00—0:30", "开场与定位", "从“记录工具”升级为“健康决策系统”"),
        ("0:30—1:40", "多模态识别", "包装/餐盘、OCR 结构化、低置信校正"),
        ("1:40—2:30", "结果解读", "结论、配料营养、证据与边界"),
        ("2:30—3:15", "健康画像", "慢病、过敏原、体检单成为硬约束"),
        ("3:15—4:20", "智能配餐", "库存、临期、天气、时间、预算共同决策"),
        ("4:20—5:00", "智膳智库", "只展示已发布且已核验内容，RAG 证据链"),
        ("5:00—6:00", "企业供应链", "ST 门店码、三端同源、作废留档与审计"),
        ("6:00—6:45", "后台审核", "人工复核、审计日志、数据飞轮"),
        ("6:45—7:25", "技术与可信设计", "Vue/Flask/模型层与五层可信机制"),
        ("7:25—8:00", "边界与收尾", "不替代检测与诊断，回到闭环价值"),
    ]
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    headers = ["时间", "环节", "讲述重点"]
    widths = [Cm(2.5), Cm(4.0), Cm(9.9)]
    # Merge last two header cells? Use 4 columns with first two and a merged content.
    hdr = table.rows[0]
    hdr.cells[0].width = widths[0]
    hdr.cells[1].width = widths[1]
    merged = hdr.cells[2].merge(hdr.cells[3])
    merged.width = widths[2]
    for idx, text in enumerate(headers):
        cell = hdr.cells[idx] if idx < 2 else merged
        set_cell_text(cell, text, 9.5, True, "FFFFFF")
        shade_cell(cell, GREEN)
        set_cell_margins(cell)
    for idx, (time_text, stage, point) in enumerate(timeline):
        row = table.add_row()
        row.cells[0].width = widths[0]
        row.cells[1].width = widths[1]
        row.cells[2].merge(row.cells[3]).width = widths[2]
        set_cell_text(row.cells[0], time_text, 9, True, GREEN_DARK)
        set_cell_text(row.cells[1], stage, 9, True, INK)
        set_cell_text(row.cells[2], point, 9, False, GRAY)
        fill = "FFFFFF" if idx % 2 == 0 else LIGHT_GRAY
        for cell in row.cells:
            shade_cell(cell, fill)
            set_cell_margins(cell)
    set_table_grid(table, [2.5, 4.0, 5.0, 4.9])
    doc.add_paragraph()

    # ---------------- Script ----------------
    add_heading(doc, "发言稿", 1)
    intro = doc.add_paragraph()
    intro.paragraph_format.space_after = Pt(4)
    ir = intro.add_run("以下正文可直接照读。灰绿色块为画面提示，不要念。")
    set_run_font(ir, 9.5, italic=True, color=GRAY)

    for idx, sec in enumerate(script_sections):
        add_heading(doc, sec["heading"], 2)
        if sec.get("stage"):
            add_stage(doc, sec["stage"])
        for para in sec["paragraphs"]:
            add_body(doc, para, size=11.5, space_after=7)

    # ---------------- Appendix ----------------
    doc.add_page_break()
    add_heading(doc, "附录一：录屏前检查", 1)
    if prep:
        for item in prep.get("bullets", []):
            add_bullet(doc, item)

    add_heading(doc, "附录二：时间不够时的压缩方案", 1)
    if compress:
        for item in compress.get("items", []):
            add_bullet(doc, item, numbered=True)
        for para in compress.get("tail", []):
            add_body(doc, para, size=10.5, indent=False)

    add_heading(doc, "附录三：一分钟项目介绍", 1)
    add_body(doc, "智膳 AI 是一个面向家庭与个人的全场景健康膳食管家。它从一张包装或餐盘照片出发，完成多模态识别、配料与营养解释、健康画像约束、智能配餐、家庭库存扣减和人工审核闭环。", indent=False)
    add_body(doc, "系统不是通用聊天机器人：结论要回到已核验的知识来源，低置信会拒答，AI 内容必须经过后台复核；企业端则把同一套食安与履约能力延伸到门店、供货商和总部。", indent=False)

    doc.core_properties.title = "智膳 AI · 8 分钟演示视频发言稿"
    doc.core_properties.subject = "比赛演示视频发言稿"
    doc.core_properties.author = "智膳 AI 项目组"
    doc.core_properties.keywords = "智膳 AI, 演示, 发言稿, 8分钟"
    doc.save(OUTPUT)
    print(f"saved: {OUTPUT}")
    print(f"script sections: {len(script_sections)}")
    print(f"paragraphs: {len(doc.paragraphs)}")


if __name__ == "__main__":
    build()
