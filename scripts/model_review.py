"""Run the hybrid self-check or an independent machine reading of the same claims."""
import argparse
import hashlib
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.model import Verifier
from src.paper_loader import ROOT, indexed, load_paper, read_jsonl, write_jsonl
from src.retrieval import Index, K
from src.validation import validate_rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["hybrid", "independent"], required=True)
    parser.add_argument("--input", type=Path, default=ROOT/"data/submission/inputs.jsonl")
    parser.add_argument("--drafts", type=Path, default=ROOT/"data/submission/llm_raw.jsonl")
    parser.add_argument("--out-dir", type=Path, default=ROOT/"outputs/review-rerun")
    parser.add_argument("--model-path")
    args = parser.parse_args()
    records = read_jsonl(args.input)
    validate_rows("input", records)
    model = Verifier(args.model_path)
    drafts = {}
    if args.mode == "hybrid":
        rows = read_jsonl(args.drafts)
        validate_rows("prediction", rows, records)
        drafts = indexed(rows)
        if set(drafts) != set(indexed(records)):
            raise ValueError("Raw predictions and inputs must have identical IDs.")
    indices, output, logs = {}, [], []
    for r in records:
        path, key, claim = r["article_path"], r["instance_id"], r["claim"]["text"]
        if path not in indices:
            indices[path] = Index(load_paper(r)["blocks"])
        index = indices[path]
        ranking = index.rank(claim)
        bids = [bid for bid, _ in ranking]
        if args.mode == "independent":
            # Fixed context policy. Read both measurement panels and surrounding prose.
            tables = [bid for bid in bids if index.by_id[bid]["kind"] == "table"][:3]
            other = [bid for bid in bids if index.by_id[bid]["kind"] != "table"]
            bids = list(dict.fromkeys(tables + other[:K-len(tables)] + bids))
        selected = [index.by_id[bid] for bid in bids[:K]]
        draft = drafts.get(key)
        start = time.monotonic()
        checks = "Reread the supplied passages. Verify model size, split, numbers and limits of causal evidence."
        out, call = model.predict(claim, selected, key, draft=draft, checks=checks if draft else None)
        elapsed = time.monotonic() - start
        output.append(out)
        trace = {"instance_id":key, "mode":args.mode, "settings":model.settings, "calls":[call],
                 "paper_sha256":hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),
                 "script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 "elapsed_seconds":round(elapsed,3), "available_blocks":len(index.blocks)}
        if draft:
            trace["prior_prediction"] = draft
        logs.append(trace)
        print(f"{key} {args.mode} {out['verdict']} {out['predicted_eids']}", flush=True)
    validate_rows("prediction",output,records)
    write_jsonl(args.out_dir/(args.mode+"_predictions.jsonl"),output)
    write_jsonl(args.out_dir/(args.mode+"_trace.jsonl"),logs)
if __name__ == "__main__":
    main()
