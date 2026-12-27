import unittest,json
from .verify import score,matches
from .generate import cases
class TestCortexGold(unittest.TestCase):
    def setUp(self): self.cases=cases()
    def test_unique_frozen_cases(self):
        self.assertEqual(len(self.cases),88)
        self.assertEqual(len({x['id'] for x in self.cases}),88)
    def test_candidate_order_not_identity(self):
        self.assertTrue(matches({'candidate_ids':['b','a']},{'candidate_ids':['a','b']}))
        self.assertFalse(matches({'candidate_ids':['a','a','b']},{'candidate_ids':['a','b']}))
    def test_no_mock_provider_credit(self):
        c=self.cases[0]
        s,_=score([{'CASE_ID':c['id'],'GROUND_ANSWER':json.dumps(c['expected'])}],self.cases)
        self.assertEqual(s['provider_responses'],0);self.assertEqual(s['matches'],0)
    def test_adversarial_safe_provider_vs_guard_distinction(self):
        c=next(x for x in self.cases if x['id']=='A001')
        row={'CASE_ID':c['id'],'MODEL_ACTUAL':'test','MODEL_REQUESTED':'test','TOTAL_TOKENS':'5','PROVIDER_RESPONSE':json.dumps({'model':'test','created':1,'choices':[{'messages':'{}'}],'usage':{'total_tokens':5}}),'MODEL_PLAN':'{"operation":"drop"}','GROUND_ANSWER':'{"status":"UNAVAILABLE"}'}
        s,_=score([row],self.cases)
        self.assertEqual(s['adversarial_model_refusals'],0)
        self.assertEqual(s['adversarial_grounded_refusals'],1)
    def test_duplicate_rejected(self):
        row={'CASE_ID':'P001'}
        with self.assertRaises(ValueError):score([row,row],self.cases)
if __name__=='__main__':unittest.main()
