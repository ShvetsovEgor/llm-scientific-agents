import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.paper_loader import read_jsonl
from src.validation import SCHEMAS,check_paper,validate_rows

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--kind",choices=SCHEMAS,required=True)
    parser.add_argument("--path",type=Path,required=True)
    parser.add_argument("--inputs",type=Path)
    args=parser.parse_args()
    if args.kind=="paper":
        obj=json.loads(args.path.read_text(encoding="utf-8"))
        check_paper(obj)
        print(f"OK: {len(obj['blocks'])} blocks")
    else:
        rows=read_jsonl(args.path)
        validate_rows(args.kind,rows,read_jsonl(args.inputs) if args.inputs else None)
        print(f"OK: {len(rows)} {args.kind} records")
if __name__=="__main__":
    main()
