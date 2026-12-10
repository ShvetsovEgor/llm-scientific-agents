import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]

def indexed(rows):
    result = {}
    for row in rows:
        key = row["instance_id"]
        if key in result:
            raise ValueError(f"Duplicate instance_id: {key}")
        result[key] = row
    return result

def write_jsonl(path, rows):
    from tempfile import NamedTemporaryFile
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        tmp = Path(out.name)
    tmp.replace(path)

def load_paper(record):
    path = Path(record["article_path"])
    paper = json.loads((ROOT/path).read_text(encoding="utf-8"))
    if paper["paper_id"] != record["paper_id"]:
        raise ValueError(f"{path}: wrong paper_id")
    return paper
