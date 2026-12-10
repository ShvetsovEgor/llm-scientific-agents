"""Five-minute defense deck. Run from the repository root."""
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path("/Users/egorshvetsov/.cursor/projects/Users-egorshvetsov-PycharmProjects-LLM-inno-Project/assets")
V1_IMG = next(ASSETS.glob("*V1*"))
V2_IMG = next(ASSETS.glob("*V2*"))
OUT = ROOT / "reports" / "defense.pptx"

W, H = 13.333333, 7.5
FONT = "Helvetica Neue"
INK = "18181B"
MUTED = "71717A"
ACCENT = "2447D5"
LINE = "D4D4D8"
BG = "FAFAF8"


def rgb(value):
    return RGBColor.from_string(value)


def blank(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(BG)
    return slide


def text(slide, x, y, w, h, content, size, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor="t"):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.auto_size = None
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame._txBody.bodyPr.set("anchor", anchor)
    lines = content.split("\n")
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(0)
        run = paragraph.add_run()
        run.text = line
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
    return box


def rule(slide, x, y, w, color=LINE, weight=0.75):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Emu(int(weight * 12700)))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    return shape


def page(slide, number, total=7):
    text(slide, 11.4, 7.05, 1.25, 0.28, f"{number}  /  {total}", 12, MUTED, align=PP_ALIGN.RIGHT)


def cover_picture(slide, path):
    # Native frame is wider than 16:9. Scale to the slide height and center-crop the sides.
    height = H
    width = height * (1024 / 523)
    left = (W - width) / 2
    slide.shapes.add_picture(str(path), Inches(left), Inches(0), height=Inches(height))


def cell_border(cell, bottom=True, header=False):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    for edge in ("lnL", "lnR", "lnT", "lnB"):
        for node in tcPr.findall(qn(f"a:{edge}")):
            tcPr.remove(node)

    def no_line(tag):
        node = etree.SubElement(tcPr, qn(f"a:{tag}"))
        etree.SubElement(node, qn("a:noFill"))

    def hairline(tag, color):
        node = etree.SubElement(tcPr, qn(f"a:{tag}"))
        node.set("w", "6350")
        fill = etree.SubElement(node, qn("a:solidFill"))
        color_node = etree.SubElement(fill, qn("a:srgbClr"))
        color_node.set("val", color)
        etree.SubElement(node, qn("a:prstDash")).set("val", "solid")

    no_line("lnL")
    no_line("lnR")
    no_line("lnT")
    hairline("lnB", "18181B" if header else "D4D4D8") if bottom else no_line("lnB")


def write_cell(cell, value, size, color, bold=False, align=PP_ALIGN.LEFT):
    cell.text = ""
    frame = cell.text_frame
    frame.word_wrap = False
    frame.margin_left = Inches(0.04)
    frame.margin_right = Inches(0.04)
    frame.margin_top = Inches(0.04)
    frame.margin_bottom = 0
    frame._txBody.bodyPr.set("anchor", "ctr")
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = value
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(color)
    cell.fill.solid()
    cell.fill.fore_color.rgb = rgb(BG)


def build():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    prs.core_properties.title = "От статьи к проверенной разметке"
    prs.core_properties.author = "Сатдаров Мурат, Швецов Егор"

    title(prs)
    papers(prs)
    claims(prs)
    architecture(prs, V1_IMG)
    architecture(prs, V2_IMG)
    summary(prs)
    runs(prs)

    OUT.parent.mkdir(exist_ok=True)
    prs.save(OUT)
    print(OUT)


def title(prs):
    slide = blank(prs)
    rule(slide, 0.72, 1.85, 1.15, ACCENT, 2)
    text(slide, 0.72, 2.1, 11.2, 2.3, "От статьи\nк проверенной разметке", 54)
    text(slide, 0.72, 4.55, 8.5, 0.7, "LLM-агент ищет доказательство утверждения\nв тексте одной научной статьи.", 22, MUTED)
    rule(slide, 0.72, 6.55, 11.9)
    text(slide, 0.72, 6.72, 7.2, 0.35, "Сатдаров Мурат     Швецов Егор", 15, INK)
    text(slide, 9.3, 6.72, 3.3, 0.35, "группа AI360", 15, ACCENT, align=PP_ALIGN.RIGHT)


def papers(prs):
    slide = blank(prs)
    text(slide, 0.72, 0.42, 8, 0.32, "Постановка", 14, MUTED)
    text(slide, 0.72, 0.82, 11, 0.7, "Две статьи, 14 утверждений", 36)
    rule(slide, 0.72, 1.75, 11.9)
    items = [
        ("01", "Does Reinforcement Fine-Tuning Improve\nGeneralization of LLM Agents?", "Xi и соавторы  ·  ICML 2026  ·  8 утверждений"),
        ("02", "Generalizing Verifiable\nInstruction Following", "Pyatkin и соавторы  ·  NeurIPS 2025  ·  6 утверждений"),
    ]
    y = 2.05
    for number, name, meta in items:
        text(slide, 0.72, y, 1.3, 0.7, number, 28, ACCENT)
        text(slide, 2.15, y, 9.5, 1.15, name, 26)
        text(slide, 2.15, y + 1.15, 9.5, 0.35, meta, 16, MUTED)
        y += 2.05
        if number == "01":
            rule(slide, 2.15, y - 0.25, 9.5)
    page(slide, 2)


def claims(prs):
    slide = blank(prs)
    text(slide, 0.72, 0.42, 10, 0.32, "Утверждения", 14, MUTED)
    text(slide, 0.72, 0.8, 11, 0.6, "По два примера из каждой статьи", 32)
    vertical = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(6.62), Inches(1.75), Emu(9525), Inches(4.9))
    vertical.fill.solid()
    vertical.fill.fore_color.rgb = rgb(LINE)
    vertical.line.fill.background()

    text(slide, 0.72, 1.7, 5.4, 0.3, "Xi  ·  ICML 2026", 14, ACCENT)
    text(slide, 0.72, 2.15, 5.5, 1.35, "На трудном WebShop обучение Qwen2.5-7B на лёгких задачах даёт прирост 60,1 пункта.", 20)
    text(slide, 0.72, 3.5, 5.5, 0.35, "Подтверждено", 14, MUTED)
    text(slide, 0.72, 4.15, 5.5, 1.2, "Эксперименты с REINFORCE++ оставлены на будущее.", 20)
    text(slide, 0.72, 5.35, 5.5, 0.55, "Опровергнуто: таблица приложения уже содержит результаты.", 14, MUTED)

    text(slide, 7.05, 1.7, 5.5, 0.3, "GVIF  ·  NeurIPS 2025", 14, ACCENT)
    text(slide, 7.05, 2.15, 5.5, 1.35, "IF-RLVR на базовой Qwen2.5-7B достигает 87,8% на IFEval и 54,7% на IFBENCH.", 20)
    text(slide, 7.05, 3.5, 5.5, 0.55, "Опровергнуто: в таблицах при тех же условиях 53,7, не 54,7.", 14, MUTED)
    text(slide, 7.05, 4.25, 5.5, 1.15, "Более широкий диапазон ограничений всегда точнее одинакового.", 20)
    text(slide, 7.05, 5.45, 5.5, 0.7, "Завышено: в статье диапазон «сопоставим и часто лучше».", 14, MUTED)
    page(slide, 3)


def architecture(prs, path):
    slide = blank(prs)
    cover_picture(slide, path)


def summary(prs):
    slide = blank(prs)
    text(slide, 0.72, 0.4, 10, 0.3, "Сравнение", 14, MUTED)
    text(slide, 0.72, 0.75, 12, 0.6, "Доля совпадений с ручной разметкой", 32)
    text(slide, 0.72, 1.5, 11.5, 0.4, "14 утверждений. Ручная разметка — эталон. Время человека записано только для шести утверждений GVIF.", 16, MUTED)

    rows = [
        ("", "Вердикт", "Весь набор блоков", "Время", False),
        ("Ручная разметка", "эталон", "эталон", "45 мин", False),
        ("Один проход Qwen 0.5B", "9/14", "0/14", "53 с", False),
        ("Агент V1", "9/14", "1/14", "154 с", False),
        ("Агент V2", "11/14", "4/14", "519 с", True),
    ]
    y = 2.25
    xs = [0.72, 5.15, 7.7, 10.7]
    widths = [4.2, 2.3, 2.8, 1.9]
    for index, row in enumerate(rows):
        header = index == 0
        size = 14 if header else 22
        color = MUTED if header else INK
        for value, x, width, align in zip(row[:4], xs, widths, [PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.LEFT, PP_ALIGN.RIGHT]):
            this = ACCENT if row[4] and value == "11/14" else color
            text(slide, x, y, width, 0.48, value, size, this, align=align, anchor="ctr")
        rule(slide, 0.72, y + 0.58, 11.9, INK if header else LINE, 1.0 if header else 0.6)
        y += 0.92
    page(slide, 6)


def runs(prs):
    slide = blank(prs)
    text(slide, 0.72, 0.28, 8, 0.28, "Прогоны", 13, MUTED)
    text(slide, 0.72, 0.52, 8, 0.4, "Вердикт и время каждого утверждения", 26)
    text(slide, 8.3, 0.58, 4.3, 0.32, "Синим отмечено расхождение с эталоном", 13, ACCENT, align=PP_ALIGN.RIGHT)

    labels = {
        "warranted": "подтв.",
        "overclaimed": "завыш.",
        "contradicted": "против",
        "insufficient": "мало",
    }
    qwen_t = [2.5, 2.4, 4.8, 2.4, 2.9, 4.6, 3.2, 2.4, 4.2, 5.7, 6.2, 3.5, 3.6, 4.5]
    rows = [
        ["xi_01", "warranted", "warranted", "2,5", "warranted", "12,6", "warranted", "17,7"],
        ["xi_02", "warranted", "warranted", "2,4", "warranted", "10,9", "warranted", "19,0"],
        ["xi_03", "warranted", "warranted", "4,8", "warranted", "18,7", "warranted", "20,3"],
        ["xi_04", "overclaimed", "warranted", "2,4", "warranted", "9,6", "warranted", "15,2"],
        ["xi_05", "warranted", "warranted", "2,9", "warranted", "11,8", "warranted", "19,8"],
        ["xi_06", "warranted", "warranted", "4,6", "warranted", "14,9", "warranted", "15,9"],
        ["xi_07", "warranted", "warranted", "3,2", "warranted", "8,9", "warranted", "21,2"],
        ["xi_08", "contradicted", "warranted", "2,4", "warranted", "7,6", "contradicted", "22,0"],
        ["GVIF_001", "warranted", "warranted", "4,2", "warranted", "7,8", "warranted", "129"],
        ["GVIF_002", "warranted", "warranted", "5,7", "warranted", "15,1", "warranted", "14,8"],
        ["GVIF_003", "contradicted", "warranted", "6,2", "warranted", "12,4", "contradicted", "33,5"],
        ["GVIF_004", "contradicted", "warranted", "3,5", "warranted", "7,7", "warranted", "25,4"],
        ["GVIF_005", "overclaimed", "warranted", "3,6", "warranted", "7,0", "overclaimed", "43,8"],
        ["GVIF_006", "warranted", "warranted", "4,5", "warranted", "9,0", "insufficient", "122"],
    ]
    header = ["", "Эталон", "Qwen", "с", "V1", "с", "V2", "с"]
    widths = [1.55, 1.35, 1.25, 0.7, 1.25, 0.85, 1.45, 0.85]
    table = slide.shapes.add_table(1 + len(rows) + 1, 8, Inches(0.62), Inches(1.08), Inches(sum(widths)), Inches(5.85)).table
    table.horz_banding = False
    table.vert_banding = False
    for index, width in enumerate(widths):
        table.columns[index].width = Inches(width)
    data = [header] + [[row[0], labels[row[1]], labels[row[2]], row[3], labels[row[4]], row[5], labels[row[6]], row[7]] for row in rows]
    data.append(["Всего", "", "9/14", "53", "9/14", "154", "11/14", "519"])
    gold = [row[1] for row in rows]
    for r, record in enumerate(data):
        for c, value in enumerate(record):
            mismatch = False
            if 0 < r <= len(rows) and c in (2, 4, 6):
                source = rows[r - 1]
                got = {2: source[2], 4: source[4], 6: source[6]}[c]
                mismatch = got != source[1]
            color = ACCENT if mismatch else (MUTED if r == 0 else INK)
            bold = r == 0 or r == len(data) - 1
            align = PP_ALIGN.RIGHT if c in (3, 5, 7) else PP_ALIGN.LEFT
            write_cell(table.cell(r, c), value, 12 if r else 12, color, bold, align)
            cell_border(table.cell(r, c), bottom=True, header=(r == 0))
        table.rows[r].height = Inches(0.355 if r else 0.32)
    text(slide, 0.72, 7.05, 8, 0.28, "подтв. подтверждено    завыш. завышено    против опровергнуто    мало недостаточно", 12, MUTED)
    page(slide, 7)
    del gold, qwen_t


if __name__ == "__main__":
    build()
