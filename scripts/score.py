import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.paper_loader import ROOT,read_jsonl
from src.metrics import score,robustness,corrections,ratio

def study(gold_path=None):
    """Report each paper against its stated reference, with explicit reference coverage."""
    from src.paper_loader import indexed
    from src.metrics import same_ids
    from src.validation import validate_rows
    sub = ROOT / "data/submission"
    inputs = read_jsonl(sub / "inputs.jsonl")
    cases = indexed(inputs)
    final = indexed(read_jsonl(sub / "final_annotations.jsonl"))
    manual = indexed(read_jsonl(sub / "manual.jsonl"))
    same_ids(cases, manual)
    if final.keys() - cases.keys():
        raise ValueError("Unknown ID in final annotations")
    validate_rows("annotation", list(final.values()), inputs)
    custom = indexed(read_jsonl(gold_path)) if gold_path else None
    if custom is not None and (not custom or custom.keys() - cases.keys()):
        raise ValueError("Empty reference or unknown ID")
    names = ("llm_raw", "agent_raw", "llm_corrected", "agent_corrected")
    records = {name: indexed(read_jsonl(sub / (name + ".jsonl"))) for name in names}
    for name, result in records.items():
        same_ids(cases, result)
        validate_rows("prediction" if name.endswith("_raw") else "annotation", list(result.values()), inputs)
    papers = {}
    references = {}
    for key, case in cases.items():
        if custom is not None and key not in custom:
            continue
        row = custom[key] if custom is not None else final.get(key, manual[key])
        references[key] = row
        papers.setdefault(case["paper_id"], []).append(key)
    result = {}
    for pid, keys in papers.items():
        gold = [references[k] for k in keys]
        metrics = {}
        for name, data in records.items():
            subset = [data[k] for k in keys]
            if name.endswith("_corrected"):
                subset = [dict(r, predicted_eids=r["supporting_eids"]) for r in subset]
            metrics[name] = score(gold, subset)
        changes = {method: corrections([records[method+"_raw"][k] for k in keys],
                                       [records[method+"_corrected"][k] for k in keys])
                   for method in ("llm", "agent")}
        result[pid] = {"n": len(keys), "reference_by_id": {k: ("custom" if custom is not None
                       else "final" if k in final else "manual") for k in keys}, "scores": metrics, "changes": changes}
    rob = ROOT / "data/robustness"
    manifest = read_jsonl(rob / "manifest.jsonl")
    robustness_scores = None
    if all(m["source_instance_id"] in references for m in manifest):
        robustness_scores = robustness(list(records["agent_raw"].values()), read_jsonl(rob/"predictions.jsonl"),
                                       manifest, list(references.values()))
    return {"papers":result, "missing_final_ids": sorted(cases.keys() - final.keys()), "robustness":robustness_scores}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--gold",type=Path,default=None)
    select=p.add_mutually_exclusive_group(required=True)
    select.add_argument("--pred",type=Path)
    select.add_argument("--study",action="store_true")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    result=study(a.gold) if a.study else score(read_jsonl(a.gold or ROOT/"data/submission/final_annotations.jsonl"),read_jsonl(a.pred))
    text=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    if a.output:a.output.write_text(text+"\n",encoding="utf-8")
    else:print(text)
if __name__=="__main__":main()
