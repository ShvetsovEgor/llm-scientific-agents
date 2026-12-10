import math
import re
from collections import Counter

K = 5
STOP = set("a an and are as at be been by does for from has in into is it its of on or that the their there these this to was were with".split())
WORDS = re.compile(r"[a-z]+(?:\+\+)?|\d+(?:\.\d+)?", re.I)

def tokens(text):
    return [t.lower() for t in WORDS.findall(text) if t.lower() not in STOP]

def analyze(claim):
    return {
        "numbers": list(dict.fromkeys(re.findall(r"(?<![\w.])[−+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?!\w|\.\d)", claim, re.I))),
        "names": list(dict.fromkeys(w for w in re.findall(r"[A-Za-z][\w.+-]*", claim) if any(c.isupper() for c in w[1:]) or any(c.isdigit() for c in w))),
        "comparison": bool(re.search(r"\b(?:than|versus|vs|higher|lower|improv\w*|drop\w*|fell|reduc\w*|gain\w*|exceed\w*)\b",claim,re.I)),
        "causal": bool(re.search(r"\b(?:caus\w*|because|leads?|weakens?|mak(?:es|ing)|depend\w*|attribut\w*)\b",claim,re.I)),
        "scope": re.findall(r"\b(?:all|every|both|only|future|unseen|held[- ]out|on average|across)\b",claim,re.I),
    }

class Index:
    def __init__(self, blocks):
        self.blocks = blocks
        self.by_id = {b["bid"]: b for b in blocks}
        if len(self.by_id) != len(blocks):
            raise ValueError("Duplicate block ID")
        self.tf = []
        self.length = []
        df = Counter()
        for b in blocks:
            terms = tokens(" ".join([b.get("section",""), b.get("label",""), b["text"]]))
            counts = Counter(terms)
            self.tf.append(counts)
            self.length.append(len(terms))
            df.update(counts.keys())
        self.mean = sum(self.length)/len(blocks) or 1
        self.idf = {w: math.log1p((len(blocks)-n+0.5)/(n+0.5)) for w,n in df.items()}

    def rank(self, query, details=None):
        words = set(tokens(query))
        hits = []
        for b, counts, length in zip(self.blocks,self.tf,self.length):
            score = 0.0
            for w in sorted(words.intersection(counts)):
                f = counts[w]
                score += self.idf[w]*f*2.2/(f+1.2*(0.25+0.75*length/self.mean))
            if details is not None and score > 0:
                if b["kind"] == "table" and (details["numbers"] or details["comparison"]):
                    score *= 1.25
                if b.get("section","").casefold() == "references":
                    score *= 0.55
            hits.append((b["bid"],score))
        return sorted(hits,key=lambda item:(-item[1],item[0]))

    def recheck(self, claim, draft, details, first):
        # Keep cited evidence, then look for an alternative on the same research question.
        words = " ".join(details["names"]) or claim
        query = words + " experiment results comparison baseline"
        if details["causal"] or details["scope"]:
            query += " limitation ablation evaluation"
        alternative = self.rank(query,details)
        ids = list(draft["predicted_eids"])
        for j in range(len(first)):
            for candidate in (alternative[j][0], first[j][0]):
                if candidate not in ids:
                    ids.append(candidate)
                if len(ids) == min(K,len(first)):
                    return ids,alternative
        return ids,alternative
