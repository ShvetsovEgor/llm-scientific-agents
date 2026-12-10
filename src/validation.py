import json
from functools import lru_cache
from jsonschema import Draft202012Validator
from .paper_loader import ROOT,load_paper,indexed

SCHEMAS={"paper":"paper","input":"claim_input","prediction":"prediction","annotation":"student_annotation","review":"review"}

@lru_cache(maxsize=None)
def schema(kind):
    raw=json.loads((ROOT/"schemas"/(SCHEMAS[kind]+".schema.json")).read_text(encoding="utf-8"))
    return Draft202012Validator(raw)

def check_paper(paper):
    schema("paper").validate(paper)
    bids=[b["bid"] for b in paper["blocks"]]
    if len(set(bids))!=len(bids):
        raise ValueError("Duplicate bid in paper")

def validate_rows(kind,rows,inputs=None):
    if not rows:
        raise ValueError(f"Empty {kind} file")
    indexed(rows)
    records=indexed(inputs) if inputs is not None else {}
    papers={}
    for row in rows:
        schema(kind).validate(row)
        key=row["instance_id"]
        inp=row if kind=="input" else records.get(key)
        if inp is None and kind!="input":
            raise ValueError(f"{key}: corresponding input required")
        p=inp["article_path"]
        if p not in papers:
            paper=load_paper(inp)
            check_paper(paper)
            papers[p]=(paper["paper_id"],{b["bid"] for b in paper["blocks"]})
        paper_id,bids=papers[p]
        if inp["paper_id"]!=paper_id:
            raise ValueError(f"Wrong paper for {key}")
        links=next((row[k] for k in ("predicted_eids","supporting_eids","suggested_eids") if k in row),[])
        if set(links)-bids:
            raise ValueError(f"{key}: unknown bid {set(links)-bids}")
        if kind in {"annotation","prediction"} and row["verdict"]!="insufficient" and not links:
            raise ValueError(f"{key}: empty evidence")
        if kind=="review" and (row["author_id"]==row["reviewer_id"] or not row["source_checked"]):
            raise ValueError(f"{key}: review must independently check the source")
        if kind=="annotation" and row["method"]=="final":
            if not row["reviewer_id"] or row["reviewer_id"]==row["annotator_id"] or row["review_status"] not in {"agreed","resolved"}:
                raise ValueError(f"{key}: unresolved or non-independent final record")
