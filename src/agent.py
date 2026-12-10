import re
from .retrieval import K, analyze

def run(model,index,claim,instance_id):
    details=analyze(claim)
    ranking=index.rank(claim,details)
    first=[index.by_id[k] for k,_ in ranking[:K]]
    draft,call1=model.predict(claim,first,instance_id)
    cited=[index.by_id[k] for k in draft["predicted_eids"]]
    normalized=" ".join(b["text"] for b in cited).replace("−","-").replace("–","-")
    missing=[n for n in details["numbers"] if not re.search(r"(?<![\d.])"+re.escape(n.replace("−","-"))+r"(?![\d.])",normalized)]
    # A missing literal may be derived by subtraction. It is a clue, never a veto.
    checks={"IDs exist":len(cited)==len(draft["predicted_eids"]),
            "claim numbers not literal in cited blocks (may be derived)":missing,
            "source kinds":[b["kind"] for b in cited]}
    ids,alternative=index.recheck(claim,draft,details,ranking)
    out,call2=model.predict(claim,[index.by_id[k] for k in ids],instance_id,draft,checks)
    return out,{"analysis":details,"ranking":ranking[:15],"draft":draft,"checks":checks,
                "alternative_ranking":alternative[:15],"calls":[call1,call2],
                "verdict_changed":draft["verdict"]!=out["verdict"],"final_reason":out["rationale_short"]}
