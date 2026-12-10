"""Record actual corrections and adjudication after the two blind readings."""
import argparse
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.metrics import LABELS
from src.paper_loader import ROOT,indexed,read_jsonl,write_jsonl,load_paper
from src.validation import validate_rows

SUB=ROOT/"data/submission"
ROB=ROOT/"data/robustness"

def ask(prompt,default=None):
    text=input(prompt+(f" [{default}]" if default is not None else "")+": ").strip()
    if text:return text
    if default is not None:return default
    raise ValueError("Поле обязательно. Предыдущие записи сохранены.")

def choose_verdict(default):
    v=ask("Вердикт "+" / ".join(LABELS),default)
    if v not in LABELS:raise ValueError("Неизвестный вердикт.")
    return v

def yes(prompt):
    return ask(prompt+" [да/нет]").casefold() in {"да","yes","y"}

def persist(path,row,kind,inp):
    validate_rows(kind,[row],[inp])
    records=indexed(read_jsonl(path))
    records[row["instance_id"]]=row
    write_jsonl(path,records.values())

def annotation(inp,method,verdict,eids,reason,author,reviewer,status,started,changes):
    return dict(instance_id=inp["instance_id"],method=method,verdict=verdict,supporting_eids=eids,
                rationale=reason,annotator_id=author,reviewer_id=reviewer,review_status=status,
                human_minutes=round((time.monotonic()-started)/60,3),changes_from_raw=changes)

def display(inp,ids):
    blocks={b["bid"]:b for b in load_paper(inp)["blocks"]}
    for bid in ids:
        b=blocks[bid]
        print(f"\n{bid}, p. {b['page']}, {b.get('label',b['section'])}\n{b['text']}")

def correct(args,cases,manual):
    raw=indexed(read_jsonl(SUB/(args.method+"_raw.jsonl")))
    method=args.method+"_corrected"
    target=SUB/(method+".jsonl")
    done=indexed(read_jsonl(target))
    for key,inp in cases.items():
        if key in done:continue
        if key not in manual:raise ValueError(f"{key}: сначала сохраните независимую ручную разметку.")
        a=raw[key]
        print("\n"+key+"\n"+inp["claim"]["text"])
        started=time.monotonic()
        print(a["verdict"],a["predicted_eids"],a["rationale_short"])
        display(inp,a["predicted_eids"])
        v=choose_verdict(a["verdict"])
        e=ask("Итоговые ID через пробел ('-' для пустого списка)"," ".join(a["predicted_eids"]) or "-")
        eids=[] if e=="-" else e.split()
        rationale=ask("Обоснование после сверки с PDF",a["rationale_short"])
        if not yes("Проверили оригинал PDF"):return
        changes=[]
        for name,old,new in [("verdict",a["verdict"],v),("supporting_eids",sorted(a["predicted_eids"]),sorted(eids)),("rationale",a["rationale_short"],rationale)]:
            if old!=new:changes.append(f"{name}: {old} -> {new}")
        row=annotation(inp,method,v,eids,rationale,args.person,args.person,"resolved",started,changes)
        persist(target,row,"annotation",inp)

def reconcile(args,cases,manual):
    blind_rows=read_jsonl(args.independent)
    if blind_rows:validate_rows("annotation",blind_rows,list(cases.values()))
    blind=indexed(blind_rows)
    final_path=SUB/"final_annotations.jsonl"
    done=indexed(read_jsonl(final_path))
    for key,inp in cases.items():
        if key in done or key not in blind:continue
        m,r=manual[key],blind[key]
        if r["annotator_id"]!=args.person or m["annotator_id"]==args.person:
            raise ValueError(f"{key}: независимое чтение должен провести другой участник под своим ID.")
        print("\n"+key+"\n"+inp["claim"]["text"])
        started=time.monotonic()
        for title,a in [("Автор",m),("Независимое чтение",r)]:
            print(title,a["verdict"],a["supporting_eids"],a["rationale"])
        display(inp,list(dict.fromkeys(m["supporting_eids"]+r["supporting_eids"])))
        if not yes("Перепроверили оригинал PDF"):return
        agreed=m["verdict"]==r["verdict"] and set(m["supporting_eids"])==set(r["supporting_eids"])
        note=ask("Какие данные сверены и как объясняется совпадение или расхождение")
        review={"instance_id":key,"author_id":m["annotator_id"],"reviewer_id":args.person,"source_checked":True,
                "agreed":agreed,"note":note,"suggested_verdict":r["verdict"],"suggested_eids":r["supporting_eids"]}
        persist(SUB/"reviews.jsonl",review,"review",inp)
        if not yes("Оба участника согласовали окончательное решение"):continue
        v=choose_verdict(m["verdict"])
        e=ask("Согласованные ID через пробел ('-' для пустого списка)"," ".join(m["supporting_eids"]) or "-")
        reason=ask("Согласованное обоснование",m["rationale"])
        eids=[] if e=="-" else e.split()
        unchanged=agreed and v==m["verdict"] and set(eids)==set(m["supporting_eids"])
        row=annotation(inp,"final",v,eids,reason,m["annotator_id"],args.person,"agreed" if unchanged else "resolved",started,[] if unchanged else [note])
        persist(final_path,row,"annotation",inp)

def equivalence(args,cases,manual):
    target=ROB/"manifest.jsonl"
    rows=read_jsonl(target)
    variants=indexed(read_jsonl(ROB/"inputs.jsonl"))
    for m in rows:
        if m["semantic_equivalence_checked"]:continue
        key=m["source_instance_id"]
        if key not in manual or manual[key]["annotator_id"]==args.person:
            raise ValueError(f"{key}: укажите второго проверяющего после независимой разметки.")
        a,b=cases[key],variants[m["variant_instance_id"]]
        print(key,m["transformation"],"\nИсходное:",a["claim"]["text"],"\nВариант:",b["claim"]["text"])
        if m["transformation"]=="article_format":
            old,new=load_paper(a)["blocks"],load_paper(b)["blocks"]
            compare=lambda xs:[{**x,"text":x["text"].split()} for x in xs]
            if compare(old)!=compare(new):raise ValueError("Обнаружено смысловое изменение.")
            print("Совпали все ID, метаданные и последовательности слов.",b["article_path"])
        if yes("Смысл, условия, числа и направление совпадают"):
            m.update(semantic_equivalence_checked=True,checked_by=args.person)
            write_jsonl(target,rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--person",required=True)
    s=p.add_subparsers(dest="action",required=True)
    c=s.add_parser("correct")
    c.add_argument("--method",choices=["llm","agent"],required=True)
    c=s.add_parser("reconcile")
    c.add_argument("--independent",required=True,type=Path)
    s.add_parser("equivalence")
    args=p.parse_args()
    ins=read_jsonl(SUB/"inputs.jsonl")
    man=read_jsonl(SUB/"manual.jsonl")
    if not man:raise SystemExit("Сначала заполните start.html и сохраните manual.jsonl в data/submission/.")
    validate_rows("annotation",man,ins)
    if any(x["method"]!="manual" for x in man):raise ValueError("Ожидается ручная разметка.")
    {"correct":correct,"reconcile":reconcile,"equivalence":equivalence}[args.action](args,indexed(ins),indexed(man))
if __name__=="__main__":main()
