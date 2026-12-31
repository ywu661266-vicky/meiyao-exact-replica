# -*- coding: utf-8 -*-
"""海报提示词 Markdown -> Word(.docx) 构建器（中文字体/表格/代码块/引用）。

v2 改良：修复 os.path.splitext 后缀处理、去掉 merge_all 无用变量、
增加目标文件被 Word/WPS 占用时的明确提示（不硬覆盖）。

依赖：python-docx

用法：
  python build_docx.py "X:\\...\\提示词.md"
  python build_docx.py --batch "E:\\海报项目"
  python build_docx.py --batch "E:\\海报项目" --merge "E:\\全集.docx" \
      --title "海南海报反向提示词全集" --subtitle "22 个主题"
  python build_docx.py a.md b.md --merge 合集.docx
"""
import argparse
import datetime
import glob
import os
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT_CN = "微软雅黑"
FONT_EN = "Calibri"
MONO = "Consolas"
C_DARK = RGBColor(0x22, 0x22, 0x22)
C_H1 = RGBColor(0x1F, 0x3A, 0x3D)
C_H2 = RGBColor(0x2E, 0x5E, 0x5E)
C_H3 = RGBColor(0x44, 0x44, 0x44)
C_MUTED = RGBColor(0x66, 0x66, 0x66)
C_ACCENT = RGBColor(0xB0, 0x4A, 0x2A)


def set_font(run, size=10.5, bold=False, color=C_DARK, mono=False, italic=False):
    run.font.name = MONO if mono else FONT_EN
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), MONO if mono else FONT_CN)


def shade(element, fill="F4F1EC", kind="p"):
    props = element._tc.get_or_add_tcPr() if kind == "cell" else element._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    props.append(shd)


def add_inline(p, text, size=10.5, base_color=C_DARK):
    for tok in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            set_font(p.add_run(tok[2:-2]), size, True, C_H1)
        elif tok.startswith("`") and tok.endswith("`"):
            set_font(p.add_run(tok[1:-1]), size - 0.5, False, C_ACCENT, mono=True)
        else:
            set_font(p.add_run(tok), size, False, base_color)


def add_table(doc, rows):
    ncol = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncol)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j in range(ncol):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            add_inline(p, row[j] if j < len(row) else "", size=9.0)
            if i == 0:
                shade(cell, "EAEFEE", kind="cell")
                for r in p.runs:
                    r.font.bold = True
                    r.font.color.rgb = C_H1
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def render_md(doc, md_text):
    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.2)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            shade(p, "F5F2EC")
            for k, cl in enumerate(code):
                if k:
                    p.add_run().add_break()
                set_font(p.add_run(cl if cl else " "), 9.0, color=RGBColor(0x33, 0x33, 0x33), mono=True)
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(
                r"^\s*\|?[\s:\-\|]+\|?\s*$", lines[i + 1]):
            rows = [[c.strip() for c in s.strip("|").split("|")]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            add_table(doc, rows)
            continue
        if not s or s in ("---", "***", "___"):
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            level, txt = len(m.group(1)), m.group(2)
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10 if level <= 2 else 7)
            p.paragraph_format.space_after = Pt(4)
            size = {1: 18, 2: 14, 3: 12, 4: 10.5}[level]
            color = {1: C_H1, 2: C_H2, 3: C_H3, 4: C_ACCENT}[level]
            add_inline(p, txt, size, color)
            for r in p.runs:
                r.font.bold = True
            i += 1
            continue
        if s.startswith(">"):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            add_inline(p, s.lstrip(">").strip(), 9.5, C_MUTED)
            for r in p.runs:
                r.font.italic = True
            i += 1
            continue
        if re.match(r"^[-*+]\s+", s):
            txt = re.sub(r"^[-*+]\s+", "", s)
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            p.paragraph_format.space_after = Pt(2)
            set_font(p.add_run("• "), 10.5, False, C_H2)
            add_inline(p, txt, 10.5)
            i += 1
            continue
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        add_inline(p, s, 10.5)
        i += 1


def new_doc():
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2)
    sec.bottom_margin = Cm(2)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    style = doc.styles["Normal"]
    style.font.name = FONT_EN
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    return doc


def safe_save(doc, out_path):
    if os.path.exists(out_path):
        try:
            with open(out_path, "r+b"):
                pass
        except OSError:
            base, ext = os.path.splitext(out_path)
            out_path = base + "_v2" + ext
            print("WARN: 目标文件被占用，改用", out_path)
    doc.save(out_path)
    return out_path


def convert_one(md_path, out_path=None):
    doc = new_doc()
    with open(md_path, encoding="utf-8") as f:
        render_md(doc, f.read())
    out_path = out_path or os.path.splitext(md_path)[0] + ".docx"
    return safe_save(doc, out_path)


def merge_all(md_paths, out_path, title="海报反向提示词全集", subtitle=""):
    full = new_doc()
    p = full.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(60)
    set_font(p.add_run(title), 26, True, C_H1)
    if subtitle:
        p2 = full.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_font(p2.add_run(subtitle), 11, False, C_MUTED)
    p3 = full.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(p3.add_run("生成日期：" + datetime.date.today().isoformat()), 10, False, C_MUTED)
    for path in md_paths:
        full.add_page_break()
        with open(path, encoding="utf-8") as f:
            render_md(full, f.read())
    return safe_save(full, out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="*", help="一个或多个 md 文件")
    ap.add_argument("--batch", help="递归处理该目录")
    ap.add_argument("--pattern", default="Seedream5.5反向提示词-*.md")
    ap.add_argument("-o", "--out", help="单篇输出路径（仅一个输入时）")
    ap.add_argument("--merge", help="合并输出 docx 路径")
    ap.add_argument("--title", default="海报反向提示词全集")
    ap.add_argument("--subtitle", default="")
    args = ap.parse_args()

    files = list(args.inputs)
    if args.batch:
        files += glob.glob(os.path.join(args.batch, "**", args.pattern), recursive=True)
    files = [os.path.abspath(f) for f in files if f.lower().endswith(".md")]
    if not files:
        raise SystemExit("未找到 md 文件")

    if args.merge:
        print("merged %d -> %s" % (len(files), merge_all(files, args.merge, args.title, args.subtitle)))
    elif args.out and len(files) == 1:
        print(convert_one(files[0], args.out))
    else:
        for f in files:
            print(convert_one(f))


if __name__ == "__main__":
    main()
