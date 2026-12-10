import argparse
import json
import sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.paper_loader import ROOT,read_jsonl,indexed,load_paper
from src.validation import validate_rows
from src.metrics import same_ids

def check(data,technical=False,llm_roles=False):
    inputs=read_jsonl(data/"inputs.jsonl")
    validate_rows("input",inputs)
    cases=indexed(inputs)
    paper_ids={r["paper_id"] for r in inputs}
    sources=read_jsonl(data/"paper_sources.jsonl")
    if len(sources)!=len(paper_ids) or {s["paper_id"] for s in sources}!=paper_ids:
        raise ValueError("Article metadata do not match inputs")
    if any(not all(s.get(k) for k in ("authors","version","title","year","source")) for s in sources):
        raise ValueError("Missing bibliographic information")
    if any(not r["claim"].get("source_location") for r in inputs):
        raise ValueError("Missing claim source")
    for pid,count in Counter(r["paper_id"] for r in inputs).items():
        if count<6:raise ValueError(f"{pid}: {count}/6 claims")
    for name in ("llm_raw","agent_raw"):
        rows=read_jsonl(data/(name+".jsonl"))
        validate_rows("prediction",rows,inputs)
        same_ids(cases,indexed(rows))
    rob=data.parent/"robustness"
    variants=read_jsonl(rob/"inputs.jsonl")
    validate_rows("input",variants)
    preds=read_jsonl(rob/"predictions.jsonl")
    validate_rows("prediction",preds,variants)
    variants_by_id=indexed(variants)
    same_ids(variants_by_id,indexed(preds))
    manifest=read_jsonl(rob/"manifest.jsonl")
    variant_ids=[m["variant_instance_id"] for m in manifest]
    if len(variant_ids)!=len(set(variant_ids)) or set(variants_by_id)!=set(variant_ids) or set(variants_by_id)&set(cases):
        raise ValueError("Invalid variant identities")
    modes=defaultdict(list)
    for m in manifest:
        s,v=m["source_instance_id"],m["variant_instance_id"]
        a,b=cases[s],variants_by_id[v]
        mode=m["transformation"]
        modes[s].append(mode)
        if a["paper_id"]!=b["paper_id"]:
            raise ValueError(f"{v}: wrong article")
        if mode=="article_format":
            if a["claim"]!=b["claim"] or a["article_path"]==b["article_path"]:
                raise ValueError(f"{v}: wrong format transformation")
            pa,pb=load_paper(a),load_paper(b)
            normalize=lambda p: [{**x,"text":x["text"].split()} for x in p["blocks"]]
            if normalize(pa)!=normalize(pb) or pa==pb:
                raise ValueError(f"{v}: format changed content or had no effect")
        elif mode=="claim_paraphrase":
            if a["article_path"]!=b["article_path"] or a["claim"]["text"]==b["claim"]["text"]:
                raise ValueError(f"{v}: wrong paraphrase")
        else:raise ValueError(f"{v}: unknown transformation")
    if len(modes)<8 or any(sorted(m)!=["article_format","claim_paraphrase"] for m in modes.values()):
        raise ValueError("Need both transformations on at least 8 distinct claims")
    print(f"Automatic part OK: {len(paper_ids)} paper(s), {len(cases)} claims, {len(variants)} variants.")
    if technical:return []
    pending=[]
    if not llm_roles and not 2<=len(paper_ids):
        pending.append("team scope: at least two distinct papers across the participants")
    people={}
    for name,method in [("manual","manual"),("llm_corrected","llm_corrected"),("agent_corrected","agent_corrected"),("reviews",None),("final_annotations","final")]:
        rows=read_jsonl(data/(name+".jsonl"))
        people[name]=indexed(rows)
        if rows:
            validate_rows("annotation" if method else "review",rows,inputs)
            if method and any(x["method"]!=method for x in rows):raise ValueError(f"{name}: wrong method")
            if method=="manual" and any(x["changes_from_raw"] for x in rows):raise ValueError("Manual annotations cannot have raw corrections")
        if set(people[name])!=set(cases):pending.append(f"{name}: {len(rows)}/{len(cases)}")
    if llm_roles:
        for name,rows in people.items():
            for key,row in rows.items():
                if name == "reviews":
                    actors = [row["author_id"],row["reviewer_id"]]
                else:
                    actors = [actor for actor in [row["annotator_id"],row["reviewer_id"]] if actor]
                    if row["human_minutes"] != 0:
                        raise ValueError(f"{key}: model role recorded human time")
                    if name == "llm_corrected" and row["annotator_id"] != row["reviewer_id"]:
                        raise ValueError(f"{key}: hybrid mode requires same-model self-check")
                if not actors or any(not actor.startswith("llm:") for actor in actors):
                    raise ValueError(f"{name}/{key}: expected explicit model identity")
        if any(not str(m.get("checked_by") or "").startswith("llm:") for m in manifest):
            pending.append("model equivalence checks incomplete")
    elif any(row["annotator_id"].startswith("llm:") for row in people["manual"].values()):
        pending.append("manual: student annotations required in human-team mode")
    if not llm_roles and people["manual"]:
        owners=defaultdict(set)
        for k,r in people["manual"].items():owners[r["annotator_id"]].add(cases[k]["paper_id"])
        if not 2<=len(owners)<=3 or any(not 1<=len(p)<=2 for p in owners.values()) or len(set.union(*owners.values()))!=sum(map(len,owners.values())):
            pending.append("manual: expected 2–3 participants with distinct articles (1–2 each)")
        for name in ("llm_corrected", "agent_corrected"):
            for key, row in people[name].items():
                actors = [row["annotator_id"]]
                if row["reviewer_id"] is not None:
                    actors.append(row["reviewer_id"])
                if any(actor not in owners or actor.startswith("llm:") for actor in actors):
                    raise ValueError(f"{name}/{key}: correction must identify a team participant")
    for k in set(people["reviews"])&set(people["manual"]):
        rev,author=people["reviews"][k],people["manual"][k]["annotator_id"]
        if rev["author_id"]!=author or rev["reviewer_id"]==author:raise ValueError(f"{k}: review identity mismatch")
        if k in people["final_annotations"]:
            f=people["final_annotations"][k]
            if f["reviewer_id"]!=rev["reviewer_id"] or f["annotator_id"]!=author:raise ValueError(f"{k}: final reviewer mismatch")
            if not rev["agreed"] and f["review_status"]!="resolved":raise ValueError(f"{k}: disagreement not resolved")
    confirmed=sum(bool(m.get("semantic_equivalence_checked") and m.get("checked_by")) for m in manifest)
    if not llm_roles:
        # The format branch above compares all normalized blocks and IDs. Only
        # paraphrases additionally require confirmation by a second participant.
        authors = {r["annotator_id"] for r in people["manual"].values()}
        confirmed = sum(
            bool(m.get("semantic_equivalence_checked") and m.get("checked_by"))
            and (m["transformation"] == "article_format" or m["checked_by"] in authors)
            for m in manifest
        )
    if confirmed<len(manifest):pending.append(f"equivalence checks: {confirmed}/{len(manifest)}")
    for m in manifest:
        k=m["source_instance_id"]
        if not llm_roles and m["transformation"]=="claim_paraphrase" and not str(m.get("checked_by") or "").startswith("llm:") and m.get("semantic_equivalence_checked") and k in people["manual"] and m["checked_by"]==people["manual"][k]["annotator_id"]:
            raise ValueError(f"{k}: paraphrase needs a second participant")
    return pending

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data-dir",type=Path,default=ROOT/"data/submission")
    p.add_argument("--technical-only",action="store_true")
    p.add_argument("--llm-roles",action="store_true",help="Validate one-paper, model-executed roles.")
    args=p.parse_args()
    pending=check(args.data_dir,args.technical_only,args.llm_roles)
    if pending:
        print("Pending:\n"+"\n".join(f"  {v}" for v in pending))
        raise SystemExit(2)
    if args.llm_roles and not args.technical_only: print("All model-executed roles complete.")
if __name__=="__main__":main()
