import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.paper_loader import ROOT,read_jsonl,load_paper

def main():
    inputs=read_jsonl(ROOT/"data/submission/inputs.jsonl")
    # One form per article. The package contains a one-paper experiment.
    paper=load_paper(inputs[0])
    rows=[r for r in inputs if r["paper_id"]==paper["paper_id"]]
    payload=json.dumps({"paper":paper,"inputs":rows},ensure_ascii=False).replace("<","\\u003c")
    html=(ROOT/"templates/blind.html").read_text(encoding="utf-8").replace("@@JSON@@",payload)
    (ROOT/"start.html").write_text(html,encoding="utf-8")
if __name__=="__main__":main()
