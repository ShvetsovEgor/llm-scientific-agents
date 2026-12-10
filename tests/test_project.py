import copy
import unittest
from src.metrics import score
from src.paper_loader import ROOT,load_paper,read_jsonl
from src.retrieval import Index,analyze
from src.validation import check_paper,validate_rows

class SciAuditTests(unittest.TestCase):
    def setUp(self):
        self.ins=read_jsonl(ROOT/"data/examples/inputs.jsonl")
        self.paper=load_paper(self.ins[0])
    def test_paper_links_and_wrong_id(self):
        check_paper(self.paper)
        pred=read_jsonl(ROOT/"data/examples/agent_raw.jsonl")
        validate_rows("prediction",pred,self.ins)
        altered=copy.deepcopy(pred)
        altered[0]["predicted_eids"]=["b999999"]
        with self.assertRaises(ValueError):validate_rows("prediction",altered,self.ins)
    def test_score_rejects_missing_instances(self):
        with self.assertRaises(ValueError):score([{"instance_id":"a"}],[])
    def test_precision_and_recall_not_swapped(self):
        gold=[{"instance_id":"a","verdict":"warranted","supporting_eids":["b1","b2"]}]
        pred=[{"instance_id":"a","verdict":"warranted","predicted_eids":["b2","b3","b4"]}]
        result=score(gold,pred)
        self.assertEqual(result["evidence_precision_micro"]["den"],3)
        self.assertEqual(result["evidence_recall_micro"]["den"],2)
        self.assertEqual(result["accuracy"]["num"],1)
    def test_whitespace_invariant_ranking(self):
        idx=Index(self.paper["blocks"])
        other=Index([{**b,"text":"\n  ".join(b["text"].split())} for b in self.paper["blocks"]])
        self.assertEqual(idx.rank("efficiency on dataset A"),other.rank("efficiency on dataset A"))
    def test_names_are_not_measurements(self):
        got=analyze("For Model2.5-7B an effect of −3.23 at 1e-6 and 60.1 points.")["numbers"]
        self.assertEqual(got,["−3.23","1e-6","60.1"])
    def test_review_not_self_authored(self):
        row=read_jsonl(ROOT/"data/examples/reviews.jsonl")[0]
        row["reviewer_id"]=row["author_id"]
        with self.assertRaises(ValueError):validate_rows("review",[row],self.ins)
    def test_blind_record_has_no_labels(self):
        for r in read_jsonl(ROOT/"data/submission/inputs.jsonl"):
            self.assertEqual(set(r),{"instance_id","paper_id","article_path","claim"})
            self.assertNotIn("verdict",r["claim"])
if __name__=="__main__":unittest.main()
