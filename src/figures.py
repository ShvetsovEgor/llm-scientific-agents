"""Find a figure in the PDF from its caption and crop that region.

Paper blocks record the page and the caption, not the drawing. The crop is the image or the
cluster of vector marks sitting just above the caption "Figure N:".
"""
import io
import re

CAPTION = re.compile(r"^(?:Figure|Fig\.?)$|Figure$|Fig\.$")
NUMBER = re.compile(r"^(\d+|[A-Z]):")
LABEL = re.compile(r"(?:Figure|Fig\.?)\s*(\d+|[A-Z])", re.I)


class FigureIndex:
    def __init__(self, pdf_path):
        import pdfplumber

        self.pdf_path = str(pdf_path)
        self.by_id = {}
        with pdfplumber.open(self.pdf_path) as pdf:
            for number, page in enumerate(pdf.pages, 1):
                regions = _regions(page)
                for caption in _captions(page):
                    box = _match(caption, regions)
                    if box is None or caption["id"] in self.by_id:
                        continue
                    self.by_id[caption["id"]] = {
                        "figure": f"Figure {caption['id']}",
                        "page": number,
                        "bbox": [round(value, 1) for value in _pad(box, caption, page.width, page.height)],
                    }

    def resolve(self, label):
        match = LABEL.search(str(label or ""))
        if not match:
            return None
        return self.by_id.get(match.group(1))

    def crop(self, label):
        import pdfplumber

        item = self.resolve(label)
        if item is None:
            known = ", ".join(figure["figure"] for figure in self.by_id.values()) or "none"
            raise KeyError(f"{label} is not a captioned figure in this PDF. Known: {known}")
        with pdfplumber.open(self.pdf_path) as pdf:
            page = pdf.pages[item["page"] - 1]
            image = page.crop(tuple(item["bbox"])).to_image(resolution=200)
            buffer = io.BytesIO()
            image.original.save(buffer, format="PNG")
        return buffer.getvalue(), item


def _captions(page):
    words = page.extract_words(x_tolerance=1.2, y_tolerance=1.5) or []
    found = []
    for index, word in enumerate(words[:-1]):
        if not CAPTION.search(word["text"]):
            continue
        number = NUMBER.match(words[index + 1]["text"])
        if not number or abs(words[index + 1]["top"] - word["top"]) > 4:
            continue
        found.append({
            "id": number.group(1),
            "x": words[index + 1]["x0"],
            "top": word["top"],
            "bottom": max(word["bottom"], words[index + 1]["bottom"]),
        })
    return found


def _regions(page):
    boxes = []
    for image in page.images or []:
        box = (image["x0"], image["top"], image["x1"], image["bottom"])
        if _area(box) > 2500:
            boxes.append(box)
    primitives = []
    for mark in list(page.rects) + list(page.curves) + list(page.lines):
        box = (mark["x0"], mark["top"], mark["x1"], mark["bottom"])
        width, height = box[2] - box[0], box[3] - box[1]
        if width > page.width * 0.85 and height < 3:
            continue
        if width < 4 and height < 4:
            continue
        primitives.append(box)
    for box in _cluster(primitives, gap=8):
        if _area(box) > 7000 and box[3] - box[1] > 36 and box[2] - box[0] > 60:
            boxes.append(box)
    return _without_containers(boxes)


def _match(caption, boxes):
    best = None
    for box in boxes:
        gap = caption["top"] - box[3]
        if gap < -36 or gap > 80:
            continue
        if not (box[0] - 12 <= caption["x"] <= box[2] + 12):
            continue
        score = (abs(gap), _area(box))
        if best is None or score < best[0]:
            best = (score, box)
    return None if best is None else best[1]


def _pad(box, caption, width, height):
    x0 = max(0, min(box[0], caption["x"]) - 6)
    top = max(0, box[1] - 6)
    x1 = min(width, max(box[2], caption["x"] + 12) + 6)
    bottom = min(height, max(box[3], caption["bottom"]) + 8)
    return (x0, top, x1, bottom)


def _cluster(boxes, gap):
    parent = list(range(len(boxes)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def touches(left, right):
        return not (left[2] + gap < right[0] or right[2] + gap < left[0] or left[3] + gap < right[1] or right[3] + gap < left[1])

    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            if touches(boxes[left], boxes[right]):
                parent[find(left)] = find(right)
    groups = {}
    for index, box in enumerate(boxes):
        groups.setdefault(find(index), []).append(box)
    return [_union(group) for group in groups.values()]


def _without_containers(boxes):
    kept = []
    for box in sorted(boxes, key=_area):
        if any(_contains(other, box) for other in kept):
            continue
        kept = [other for other in kept if not _contains(box, other)]
        kept.append(box)
    return kept


def _contains(outer, inner):
    return outer[0] <= inner[0] + 2 and outer[1] <= inner[1] + 2 and outer[2] >= inner[2] - 2 and outer[3] >= inner[3] - 2 and _area(outer) > _area(inner) * 1.15


def _union(boxes):
    return (min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes), max(box[3] for box in boxes))


def _area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])
