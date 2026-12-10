"""Turn a scientific PDF into ordered text blocks with stable ids.

The extractor reads any PDF. It does not check a file hash and it does not use
coordinates measured for one article. Figures drawn as graphics are marked, not invented.
"""
import argparse
import json
import re
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
HYPHEN_PREFIX = re.compile(
    r"(?:multi|cross|single|fine|post|pre|non|co|re|well|out|in|self|over|under|inter|intra|semi|anti|sub|super)-$",
    re.I,
)
HEADING = re.compile(r"^(?:\d+(?:\.\d+)*)\s+\S")
CAPTION = re.compile(r"^(?:Figure|Fig\.|Table)\s+\d+\b", re.I)


def clean(text):
    text = text.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("\u00ad", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def slug(stem):
    words = re.findall(r"[A-Za-z0-9]+", stem)
    return "_".join(words)[:80] or "paper"


def line_text(chars):
    chars = sorted(chars, key=lambda c: c["x0"])
    parts = []
    previous = None
    for char in chars:
        if previous is not None:
            gap = char["x0"] - previous["x1"]
            size = max(char.get("size") or 10, 6)
            if gap > max(1.15, 0.17 * size):
                parts.append(" ")
        parts.append(char["text"])
        previous = char
    return clean("".join(parts))


def inside(char, boxes):
    x = (char["x0"] + char["x1"]) / 2
    y = char["top"]
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes)


def page_lines(page, skip_boxes):
    chars = [c for c in page.chars if c["x0"] >= 48 and not inside(c, skip_boxes)]
    chars.sort(key=lambda c: (c["top"], c["x0"]))
    raw = []
    for char in chars:
        if not raw or abs(char["top"] - raw[-1][0]["top"]) > 2.2:
            raw.append([char])
        else:
            raw[-1].append(char)
    segments = []
    for group in raw:
        group.sort(key=lambda c: c["x0"])
        pieces = [[group[0]]]
        for left, right in zip(group, group[1:]):
            if right["x0"] - left["x1"] > 22:
                pieces.append([right])
            else:
                pieces[-1].append(right)
        for piece in pieces:
            text = line_text(piece)
            if len(text) < 2 or re.fullmatch(r"\d{1,3}", text):
                continue
            fonts = " ".join(c.get("fontname") or "" for c in piece)
            segments.append({
                "top": piece[0]["top"],
                "bottom": max(c["bottom"] for c in piece),
                "x0": piece[0]["x0"],
                "x1": piece[-1]["x1"],
                "size": max(c.get("size") or 0 for c in piece),
                "font": fonts,
                "text": text,
            })
    return segments


def reading_order(segments, width):
    if not segments:
        return []
    left = [s for s in segments if s["x1"] < width * 0.62 and len(s["text"]) > 25]
    right = [s for s in segments if s["x0"] > width * 0.45 and len(s["text"]) > 25]
    two_columns = len(left) >= 6 and len(right) >= 6
    if not two_columns:
        return sorted(segments, key=lambda s: (s["top"], s["x0"]))
    mid = width / 2

    def full(item):
        return item["x1"] - item["x0"] > width * 0.55

    ordered, bucket = [], []

    def flush():
        ordered.extend(sorted((s for s in bucket if (s["x0"] + s["x1"]) / 2 < mid), key=lambda s: s["top"]))
        ordered.extend(sorted((s for s in bucket if (s["x0"] + s["x1"]) / 2 >= mid), key=lambda s: s["top"]))
        bucket.clear()

    for segment in sorted(segments, key=lambda s: s["top"]):
        if full(segment):
            flush()
            ordered.append(segment)
        else:
            bucket.append(segment)
    flush()
    return ordered


def is_heading(segment, body_size):
    text = segment["text"]
    words = text.split()
    if CAPTION.match(text) or len(words) > 14 or len(text) > 120 or text.endswith((",", ";", ":")):
        return False
    if text in {"Abstract", "References", "Acknowledgements", "Acknowledgement", "Appendix"}:
        return True
    rest = re.sub(r"^(?:\d+(?:\.\d+)*|[A-Z])\s+", "", text).replace("vs.", "")
    numbered = re.match(r"^(?:\d+(?:\.\d+)*|[A-Z])\s+[A-Z]", text) and "." not in rest and "," not in text
    larger = segment["size"] >= body_size + 1.6 and not text.endswith(".")
    return bool(numbered or larger)


def looks_like_table(table):
    rows = table.extract() or []
    cells = [clean(cell) for row in rows for cell in row if cell and clean(cell)]
    width = max((len(row) for row in rows), default=0)
    if len(rows) < 2 or width < 2 or len(cells) < 4:
        return False
    filled = sum(1 for row in rows for cell in row if cell and clean(cell))
    total = sum(len(row) for row in rows) or 1
    return filled / total >= 0.35 and max(map(len, cells)) <= 180


def table_text(table):
    lines = []
    for row in table.extract() or []:
        values = [clean(cell).replace("\n", " ") for cell in row if cell and clean(cell)]
        if values:
            lines.append(" | ".join(values))
    return "\n".join(lines)


def graphic_boxes(page):
    kept = []
    for found in page.find_tables():
        x0, y0, x1, y1 = found.bbox
        if looks_like_table(found):
            continue
        if (y1 - y0) > 80 and (x1 - x0) > 140:
            kept.append((x0, y0, x1, y1))
    for image in page.images or []:
        area = (image.get("x1", 0) - image.get("x0", 0)) * (image.get("bottom", 0) - image.get("top", 0))
        if area > 8000:
            kept.append((image.get("x0", 0), image.get("top", 0), image.get("x1", 0), image.get("bottom", 0)))
    return kept


def join_hyphen(left, right):
    if left.endswith("-") and right[:1].islower():
        return left + right if HYPHEN_PREFIX.search(left) else left[:-1] + right
    return left + " " + right


def title_of(pages_of_segments):
    first = pages_of_segments[0] if pages_of_segments else []
    candidates = [s for s in first if s["top"] < 220 and len(s["text"]) > 8]
    if not candidates:
        return "Untitled paper"
    largest = max(s["size"] for s in candidates)
    return clean(" ".join(s["text"] for s in candidates if s["size"] >= largest - 0.6 and s["top"] < 180))


def extract(path, paper_id, title=None):
    blocks = []
    section = "Front matter"
    pages = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            regions = graphic_boxes(page)
            segments = reading_order(page_lines(page, regions), page.width)
            for segment in segments:
                segment["page"] = number
            pages.append(segments)
            if regions:
                segments.append({
                    "top": min(box[1] for box in regions),
                    "bottom": min(box[1] for box in regions),
                    "x0": 0,
                    "x1": page.width,
                    "size": 10,
                    "font": "",
                    "text": "A figure on this page is graphical and was not transcribed. Values that appear only in the drawing stay in the PDF.",
                    "page": number,
                    "kind": "other",
                })
            for found in page.find_tables():
                if not looks_like_table(found):
                    continue
                body = table_text(found)
                if not body:
                    continue
                segments.append({
                    "top": found.bbox[1],
                    "bottom": found.bbox[1],
                    "x0": found.bbox[0],
                    "x1": found.bbox[2],
                    "size": 9,
                    "font": "",
                    "text": body,
                    "page": number,
                    "kind": "table",
                })
            segments.sort(key=lambda s: (s["top"], s["x0"]))
    body_size = 10
    sizes = [s["size"] for page in pages for s in page if s["size"]]
    if sizes:
        body_size = sorted(sizes)[len(sizes) // 2]
    display_title = title or title_of(pages)

    def add(kind, page, text, label=None):
        text = clean(text)
        if not text:
            return
        block = {"bid": f"b{len(blocks) + 1:03d}", "kind": kind, "section": section, "page": page, "text": text}
        if label:
            block["label"] = label
        blocks.append(block)

    current = None

    def flush():
        nonlocal current
        if current and current["text"]:
            add(current["kind"], current["page"], current["text"], current.get("label"))
        current = None

    for page_segments in pages:
        for segment in page_segments:
            forced = segment.get("kind")
            text = segment["text"]
            if forced in {"other", "table"}:
                flush()
                label = "Table" if forced == "table" else None
                add(forced, segment["page"], text, label)
                continue
            if is_heading(segment, body_size):
                flush()
                if text != display_title:
                    section = text
                add("heading", segment["page"], text)
                continue
            if CAPTION.match(text):
                flush()
                label = text.split(":", 1)[0].split(".", 1)[0]
                add("caption", segment["page"], text, label[:80])
                continue
            if current is None:
                current = {"kind": "text", "page": segment["page"], "text": text, "bottom": segment["bottom"]}
                continue
            gap = segment["top"] - current["bottom"]
            if segment["page"] != current["page"] or gap > 6:
                flush()
                current = {"kind": "text", "page": segment["page"], "text": text, "bottom": segment["bottom"]}
                continue
            current["text"] = join_hyphen(current["text"], text)
            current["bottom"] = segment["bottom"]
        flush()
    if not blocks:
        raise ValueError(f"No text blocks extracted from {path}")
    return {
        "paper_id": paper_id,
        "title": display_title,
        "blocks": blocks,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--paper-id", help="Defaults to a slug of the PDF file name")
    parser.add_argument("--title")
    parser.add_argument("--output", type=Path, help="Defaults to data/papers/<paper_id>.json")
    args = parser.parse_args()
    paper_id = args.paper_id or slug(args.pdf.stem)
    output = args.output or ROOT / "data" / "papers" / f"{paper_id}.json"
    paper = extract(args.pdf, paper_id, args.title)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pages = sorted({block["page"] for block in paper["blocks"]})
    print(f"{output}: {len(paper['blocks'])} blocks, pages {pages[0]}–{pages[-1]}")


if __name__ == "__main__":
    main()
