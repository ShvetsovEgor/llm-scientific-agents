"""Counts are retained alongside ratios, including on the robustness transformations."""
from collections import Counter
from statistics import median, mean
from .paper_loader import indexed

LABELS=("warranted","overclaimed","contradicted","insufficient")

def ratio(a,b):
    return {"num":a,"den":b,"value":a/b if b else None}

def same_ids(a,b):
    if set(a)!=set(b):
        raise ValueError(f"Different or missing instance IDs: {sorted(set(a)^set(b))}")

def score(gold, predictions):
    gold,pred=indexed(gold),indexed(predictions)
    if not gold:raise ValueError("No reference annotations")
    same_ids(gold,pred)
    conf={a:{b:0 for b in LABELS} for a in LABELS}
    hits=n_pred=n_gold=exact=correct=0
    for key,g in gold.items():
        p=pred[key]
        conf[g["verdict"]][p["verdict"]]+=1
        correct+=g["verdict"]==p["verdict"]
        a,b=set(g["supporting_eids"]),set(p["predicted_eids"])
        hits+=len(a&b)
        n_pred+=len(b)
        n_gold+=len(a)
        exact+=a==b
    present=[c for c in LABELS if sum(conf[c].values())]
    f1={c:2*conf[c][c]/(sum(conf[c].values())+sum(row[c] for row in conf.values())) for c in present}
    return {"accuracy":ratio(correct,len(gold)),"evidence_precision_micro":ratio(hits,n_pred),
            "evidence_recall_micro":ratio(hits,n_gold),"evidence_exact":ratio(exact,len(gold)),
            "confusion_true_by_pred":conf,"errors_by_reference_class":{c:sum(conf[c].values())-conf[c][c] for c in LABELS},
            "f1_by_present_class":f1,"macro_f1_present":mean(f1.values())}

def robustness(original,variants,manifest,gold=None):
    original,variants=indexed(original),indexed(variants)
    references=indexed(gold) if gold is not None else None
    ids=[m["variant_instance_id"] for m in manifest]
    if len(set(ids))!=len(ids) or set(ids)!=set(variants):
        raise ValueError("Manifest and variant predictions do not match")
    results={}
    for mode in ("claim_paraphrase","article_format"):
        subset=[m for m in manifest if m["transformation"]==mode]
        pairs=[(m["source_instance_id"],m["variant_instance_id"]) for m in subset]
        if len(pairs)!=len({s for s,_ in pairs}) or not pairs:
            raise ValueError(f"Invalid source IDs for {mode}")
        kept_v=kept_e=kept_reason=0
        pairs_detail=[]
        for s,v in pairs:
            a,b=original[s],variants[v]
            verdict_same=a["verdict"]==b["verdict"]
            eids_same=set(a["predicted_eids"])==set(b["predicted_eids"])
            kept_v+=verdict_same
            kept_e+=eids_same
            kept_reason+=a["rationale_short"]==b["rationale_short"]
            pairs_detail.append({"source":s,"variant":v,"same_verdict":verdict_same,"same_evidence":eids_same})
        item={"verdict_unchanged":ratio(kept_v,len(pairs)),"evidence_set_unchanged":ratio(kept_e,len(pairs)),
              "rationale_verbatim_unchanged":ratio(kept_reason,len(pairs)),"cases":pairs_detail,
              "equivalence_model_confirmed":sum(bool(m.get("semantic_equivalence_checked") and str(m.get("checked_by") or "").startswith("llm:")) for m in subset),
              "equivalence_human_confirmed":sum(bool(m.get("semantic_equivalence_checked") and m.get("checked_by") and not m["checked_by"].startswith("llm:")) for m in subset)}
        if references is not None:
            before=sum(original[s]["verdict"]==references[s]["verdict"] for s,_ in pairs)
            after=sum(variants[v]["verdict"]==references[s]["verdict"] for s,v in pairs)
            item.update(accuracy_before=ratio(before,len(pairs)),accuracy_after=ratio(after,len(pairs)))
        results[mode]=item
    return results

def corrections(raw,checked):
    if not checked:return None
    a,b=indexed(raw),indexed(checked)
    same_ids(a,b)
    # In the submitted annotations an unmeasured duration is encoded as zero.
    times = [x["human_minutes"] for x in b.values() if x["human_minutes"] > 0]
    return {"n":len(b),"verdict_changed":sum(x["verdict"]!=a[k]["verdict"] for k,x in b.items()),
            "evidence_set_changed":sum(set(x["supporting_eids"])!=set(a[k]["predicted_eids"]) for k,x in b.items()),
            "references_added":sum(len(set(x["supporting_eids"])-set(a[k]["predicted_eids"])) for k,x in b.items()),
            "references_removed":sum(len(set(a[k]["predicted_eids"])-set(x["supporting_eids"])) for k,x in b.items()),
            "timed_examples":len(times),
            "human_minutes_total":sum(times) if len(times) == len(b) else None,
            "human_minutes_mean":mean(times) if times else None,
            "human_minutes_median":median(times) if times else None}
