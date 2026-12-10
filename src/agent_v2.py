"""Search, decide whether the excerpts are enough, and change the query if they are not.

The model never receives the manual verdict. When an excerpt names a figure, a vision model
describes the cropped chart before the verdict is accepted.
"""
import json
import re

from .figures import LABEL, FigureIndex
from .paper_loader import ROOT
from .retrieval import analyze

MAX_SEARCH_STEPS = 4
BLOCKS_PER_SEARCH = 4
MAX_FIGURE_READS = 2
EXCERPT_CHARS = 2500
VERDICTS = {"warranted", "overclaimed", "contradicted", "insufficient"}
TAGS = {
    "numerical_inconsistency",
    "unsupported_generalization",
    "evidence_missing_or_incomplete",
    "comparison_not_supported",
    "mismatched_experimental_conditions",
    "other",
}

PLAN = """You prepare one search query for an English scientific paper. The claim may be in another language.
Return one JSON object and nothing else:
{"thought": "which names, numbers and conditions must be found", "query": "English keywords and the exact numbers"}
Do not give a verdict. Keep every number that appears in the claim. Prefer table names, model names, metrics and section terms that would occur in the paper."""

ASSESS = """You are checking one scientific claim against excerpts retrieved from that paper. The correct verdict is not given to you.
Use only the excerpts below. A number, model or condition that is not written there is not evidence.
Verdicts:
- warranted: the excerpts support the claim as written, including its numbers and scope;
- overclaimed: the excerpts support a narrower or weaker statement than the claim;
- contradicted: an excerpt states the opposite or a different number for the same condition;
- insufficient: the excerpts still do not decide the claim.
If the excerpts are not enough, set "sufficient" to false, write what is already established in "note", and put a different search in "next_query". next_query is 8 to 16 English keywords, not a question. Keep the benchmark, model and metric names, and add the missing table, condition or limitation.
If an excerpt mentions Figure N or Fig. N, set "figure" to that label, for example "Figure 5". A vision model returns a reading and an analysis of the cropped chart. Use the analysis for the direction of a comparison: which series is higher, whether lines cross, and whether that order holds across the chart. Do not turn the analysis into a new percentage. A precise value counts only when it is printed in a text block or listed under Printed numbers.
Cite only block ids shown in this conversation. Return one JSON object:
{"thought": "...", "sufficient": false, "note": "...", "next_query": "...", "figure": null, "verdict": null, "predicted_eids": [], "confidence": 0.0, "issue_tags": [], "rationale_short": ""}
When sufficient is true, verdict is one of the four labels, predicted_eids lists the deciding blocks, confidence is from 0 to 1, and rationale_short is one or two Russian sentences that quote the numbers you used.
issue_tags is a subset of: numerical_inconsistency, unsupported_generalization, evidence_missing_or_incomplete, comparison_not_supported, mismatched_experimental_conditions, other."""

AUDIT = """Recheck the proposal against the cited excerpts only. Look for a number, condition or scope that overturns it.
You may keep or change the verdict. Do not add a block id that is not in the excerpts.
A Python check lists claim numbers that are not literal strings in the cited blocks. That list is a clue, never a veto: a number may be derived, for example by subtraction. Do not reject a verdict only because a number is missing as a literal.
Return one JSON object with the same fields as the proposal: thought, sufficient, note, next_query, figure, verdict, predicted_eids, confidence, issue_tags, rationale_short.
sufficient must be true. rationale_short stays in Russian and must mention the concrete numbers or the missing fact."""

FIGURE = """You read one cropped scientific figure, then analyze only what is visible. You do not judge a written claim.

Reading:
- Copy a word or a number only when every character is visible. Otherwise write unreadable.
- Never replace an unclear label with a familiar name, dataset, model or round number.
- A word cut off at the edge of the crop stays cut off. Do not finish it.
- Axis ticks belong only under Y axis or X axis. If you cannot read each tick, write unreadable. Do not invent an even sequence.
- A rotated category you cannot spell is unreadable.
- Legend: one line per colored mark. If you cannot spell the text, write the color and unreadable.
- Printed numbers are digits on a bar or beside a point. If there are none or they are blurry, write none.

Analysis:
- Compare the marks by eye. Say which series is higher, whether a line rises, falls, stays flat, or crosses another.
- For bars, say which bar in a group is taller and whether that order stays the same across the chart.
- Use a legend name when you can read it. Otherwise use the color.
- Do not invent a difference, a percentage, or a value that is not under Printed numbers.
- If the order is unclear, write unclear.

Reply in plain text, in this order:
Caption:
Chart type:
Y axis:
X axis:
Legend:
Printed numbers:
Analysis:"""


def locate_pdf(paper):
    candidates = [
        ROOT / "data" / "source" / f"{paper['paper_id']}.pdf",
        ROOT / "data" / "source" / "xi26b.pdf" if paper.get("paper_id") == "XI2026" else None,
        ROOT / f"{paper['title']}.pdf",
    ]
    for path in candidates:
        if path is not None and path.is_file():
            return path
    return None


def run(client, index, claim, instance_id, pdf_path=None):
    return _run(client, index, claim, instance_id, pdf_path, iterative=True)


def run_baseline(client, index, claim, instance_id, pdf_path=None):
    return _run(client, index, claim, instance_id, pdf_path, iterative=False)


def _run(client, index, claim, instance_id, pdf_path, iterative):
    call_start = len(client.calls)
    steps = []
    notes = []
    packet = []
    seen = set()
    numbers = analyze(claim)["numbers"]
    plan, plan_call = client.json_call(
        instructions=PLAN,
        text=f"Claim:\n{claim}\n\nNumbers already detected: {', '.join(numbers) or 'none'}",
        **client.settings["planner"],
    )
    query = str(plan.get("query") or claim).strip()
    anchor = query
    _show(instance_id, {"tool": "plan_search", "thought": plan.get("thought") or plan_call["reasoning"], "query": query})
    steps.append({"tool": "plan_search", "thought": plan.get("thought"), "reasoning": plan_call["reasoning"], "query": query, "call": plan_call["call"]})

    decision = None
    figure_reads = 0
    seen_figures = set()
    figures = FigureIndex(pdf_path) if pdf_path and iterative else None
    limit = MAX_SEARCH_STEPS if iterative else 1
    for step in range(1, limit + 1):
        search_query = query if step == 1 else f"{anchor} {query}"
        hits = _search(index, search_query, seen)
        if not hits:
            steps.append({"tool": "search", "step": step, "query": search_query, "hits": []})
            _show(instance_id, {"tool": "search", "query": search_query, "hits": []})
            break
        packet.extend(hits)
        seen.update(block["bid"] for block in hits)
        shown = _format(hits)
        _show(instance_id, {"tool": "search", "query": search_query, "hits": [_preview(block) for block in hits]})
        steps.append({"tool": "search", "step": step, "query": search_query, "hits": [_preview(block) for block in hits]})

        must_decide = (not iterative) or step == limit
        decision, raw = _assess(client, claim, notes, shown, query, must_decide)
        event = _decision_event("assess", step, decision, raw)
        steps.append(event)
        _show(instance_id, event)

        label = _figure_request(decision, hits, seen_figures)
        if iterative and label and figure_reads < MAX_FIGURE_READS:
            figure_reads += 1
            seen_figures.add(_figure_key(label))
            note, figure_event = _read_figure(client, figures, label, instance_id)
            steps.append(figure_event)
            if note:
                notes.append(note)
                decision, raw = _assess(client, claim, notes, shown, query, must_decide)
                event = _decision_event("assess_after_figure", step, decision, raw)
                steps.append(event)
                _show(instance_id, event)

        if decision["sufficient"] or must_decide:
            break
        nxt = decision["next_query"].strip()
        if not nxt or nxt.casefold() == query.casefold():
            break
        if decision["note"]:
            notes.append(decision["note"])
        query = nxt

    if decision is None or not decision["sufficient"]:
        decision, raw = _assess(client, claim, notes, _format(packet), query, True)
        event = _decision_event("assess_final", limit, decision, raw)
        steps.append(event)
        _show(instance_id, event)

    cited = [index.by_id[bid] for bid in decision["predicted_eids"] if bid in index.by_id and bid in seen]
    checks = _citation_checks(claim, decision["predicted_eids"], cited)
    check_event = {"tool": "check_citations", **checks}
    steps.append(check_event)
    _show(instance_id, check_event)
    if iterative:
        checked, raw = _audit(client, claim, cited, decision, notes, checks)
        event = _decision_event("self_check", None, checked, raw)
        event["verdict_changed"] = checked["verdict"] != decision["verdict"]
        steps.append(event)
        _show(instance_id, event)
        decision = checked

    output = _prediction(instance_id, decision, seen)
    made = client.calls[call_start:]
    trace = {
        "architecture": "v2-search-until-sufficient" if iterative else "v2-baseline-one-pass",
        "settings": client.settings,
        "notes": notes,
        "steps": steps,
        "calls": made,
        "usage": {
            "calls": len(made),
            "input_tokens": sum(call["input_tokens"] for call in made),
            "output_tokens": sum(call["output_tokens"] for call in made),
        },
    }
    return output, trace


def _assess(client, claim, notes, shown, query, must_decide):
    extra = "\nThis is the last look. Set sufficient to true and choose a verdict. Use insufficient if the excerpts still do not decide the claim." if must_decide else ""
    history = "\n".join(f"- {note}" for note in notes) or "none"
    text = f"Claim:\n{claim}\n\nPrevious query:\n{query}\n\nEstablished so far:\n{history}\n\nNew excerpts:\n{shown or 'none'}{extra}"
    data, raw = client.json_call(instructions=ASSESS, text=text, **client.settings["assessor"])
    return _normalize_decision(data, must_decide), raw


def _citation_checks(claim, proposed_eids, cited):
    numbers = analyze(claim)["numbers"]
    normalized = " ".join(block["text"] for block in cited).replace("−", "-").replace("–", "-")
    missing = []
    for number in numbers:
        pattern = r"(?<![\d.])" + re.escape(number.replace("−", "-")) + r"(?![\d.])"
        if not re.search(pattern, normalized):
            missing.append(number)
    found = {block["bid"] for block in cited}
    return {
        "IDs exist": all(bid in found for bid in proposed_eids),
        "claim numbers not literal in cited blocks (may be derived)": missing,
        "source kinds": [block["kind"] for block in cited],
    }


def _audit(client, claim, blocks, proposal, notes, checks):
    history = "\n".join(f"- {note}" for note in notes) or "none"
    text = (
        f"Claim:\n{claim}\n\nFigure notes already read:\n{history}\n\n"
        f"Checks on cited excerpts:\n{json_dumps(checks)}\n\n"
        f"Proposal:\n{json_dumps(proposal)}\n\nCited excerpts:\n{_format(blocks) or 'none'}"
    )
    try:
        data, raw = client.json_call(instructions=AUDIT, text=text, **client.settings["self_check"])
    except (ValueError, json.JSONDecodeError) as error:
        decision = dict(proposal)
        decision["sufficient"] = True
        return decision, {"reasoning": "", "call": {"error": str(error)[:500]}}
    decision = _normalize_decision(data, True)
    allowed = {block["bid"] for block in blocks}
    decision["predicted_eids"] = [bid for bid in decision["predicted_eids"] if bid in allowed]
    return decision, raw


def _read_figure(client, figures, label, instance_id):
    event = {"tool": "read_figure", "figure": label, "model": client.settings["vlm"]}
    if figures is None:
        event["error"] = "PDF is not available locally, so the figure was not cropped."
        _show(instance_id, event)
        return "", event
    try:
        png, meta = figures.crop(label)
        event.update({"page": meta["page"], "bbox": meta["bbox"], "resolved": meta["figure"]})
        figure = client.settings["figure"]
        raw = client.complete(
            instructions=FIGURE,
            text=f"Read and analyze this crop of {meta['figure']}, page {meta['page']}. Keep the headings. The analysis compares the visible marks and adds no new numbers.",
            temperature=figure["temperature"],
            max_output_tokens=figure["max_output_tokens"],
            model=client.vlm_name,
            image_png=png,
            reasoning={"effort": figure["reasoning_effort"]},
        )
    except Exception as error:
        event["error"] = str(error)[:500]
        _show(instance_id, event)
        return "", event
    transcription = raw["text"].strip()
    event.update({"reasoning": raw["reasoning"], "transcription": transcription, "call": raw["call"]})
    _show(instance_id, event)
    note = (
        f"{meta['figure']} on page {meta['page']}, cropped from the PDF. The vision model first transcribes the crop, then compares the visible marks. "
        "Use the analysis for which series is higher and whether lines cross. Do not turn it into a percentage. "
        f"{transcription}"
    )
    return note, event


def _figure_request(decision, blocks, seen_figures):
    label = decision.get("figure") or _mentioned_figure(blocks)
    if not label or _figure_key(label) in seen_figures:
        return None
    return label


def _mentioned_figure(blocks):
    captions, mentions = [], []
    for block in blocks:
        labels = [f"Figure {match.group(1)}" for match in LABEL.finditer(block["text"])]
        if block["kind"] == "caption":
            captions.extend(labels)
        mentions.extend(labels)
    if captions:
        return captions[-1]
    return mentions[-1] if mentions else None


def _figure_key(label):
    match = LABEL.search(str(label))
    return match.group(1) if match else str(label)


def _clean_figure(value):
    if value is None or str(value).strip().lower() in {"", "null", "none"}:
        return None
    return str(value).strip()


def _search(index, query, seen):
    ranked = index.rank(query)
    chosen = []
    for bid, score in ranked:
        if score <= 0 or bid in seen:
            continue
        chosen.append(index.by_id[bid])
        if len(chosen) == BLOCKS_PER_SEARCH:
            break
    return chosen


def _format(blocks):
    parts = []
    for block in blocks:
        label = f" label={block['label']}" if block.get("label") else ""
        text = block["text"][:EXCERPT_CHARS]
        parts.append(f"[{block['bid']} | {block['kind']} | p.{block['page']} | {block.get('section', '')}{label}]\n{text}")
    return "\n\n".join(parts)


def _preview(block):
    return {"bid": block["bid"], "page": block["page"], "kind": block["kind"], "preview": " ".join(block["text"].split())[:180]}


def _normalize_decision(data, must_decide):
    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        verdict = "insufficient" if must_decide else None
    eids = []
    for bid in data.get("predicted_eids") or []:
        if isinstance(bid, str) and bid not in eids:
            eids.append(bid)
    tags = []
    for tag in data.get("issue_tags") or []:
        if tag in TAGS and tag not in tags:
            tags.append(tag)
    try:
        confidence = min(1.0, max(0.0, float(data.get("confidence") or 0)))
    except (TypeError, ValueError):
        confidence = 0.0
    sufficient = bool(data.get("sufficient")) or (must_decide and verdict in VERDICTS)
    return {
        "thought": str(data.get("thought") or "").strip(),
        "sufficient": sufficient,
        "note": str(data.get("note") or "").strip(),
        "next_query": str(data.get("next_query") or "").strip(),
        "figure": _clean_figure(data.get("figure")),
        "verdict": verdict if sufficient else None,
        "predicted_eids": eids,
        "confidence": round(confidence, 4),
        "issue_tags": tags,
        "rationale_short": str(data.get("rationale_short") or "").strip(),
    }


def _prediction(instance_id, decision, seen):
    eids = [bid for bid in decision["predicted_eids"] if bid in seen]
    verdict = decision["verdict"] if decision["verdict"] in VERDICTS else "insufficient"
    if verdict != "insufficient" and not eids:
        verdict = "insufficient"
        decision["issue_tags"] = list(dict.fromkeys([*decision["issue_tags"], "evidence_missing_or_incomplete"]))
    rationale = decision["rationale_short"] or decision["note"] or "The retrieved excerpts do not decide the claim."
    return {
        "instance_id": instance_id,
        "verdict": verdict,
        "confidence": decision["confidence"],
        "predicted_eids": eids,
        "issue_tags": decision["issue_tags"],
        "rationale_short": rationale,
    }


def _decision_event(tool, step, decision, raw):
    event = {"tool": tool, "step": step, "reasoning": raw["reasoning"], "call": raw["call"]}
    event.update(decision)
    return event


def _show(instance_id, event):
    print(f"\n[{instance_id}] {event['tool']}", flush=True)
    for key in ("thought", "reasoning", "query", "sufficient", "note", "next_query", "figure", "resolved", "page", "bbox", "verdict", "predicted_eids", "IDs exist", "claim numbers not literal in cited blocks (may be derived)", "error"):
        value = event.get(key)
        if value not in (None, "", [], False):
            text = value if isinstance(value, str) else json_dumps(value)
            print(f"  {key}: {text[:700]}", flush=True)
    if event.get("transcription"):
        print(f"  transcription: {event['transcription'][:700]}", flush=True)
    if "hits" in event and not event["hits"]:
        print("  no new blocks", flush=True)
    for hit in event.get("hits") or []:
        if isinstance(hit, dict):
            print(f"  {hit['bid']}  {hit['preview']}", flush=True)
        else:
            print("  no new blocks", flush=True)


def json_dumps(value):
    return json.dumps(value, ensure_ascii=False)
