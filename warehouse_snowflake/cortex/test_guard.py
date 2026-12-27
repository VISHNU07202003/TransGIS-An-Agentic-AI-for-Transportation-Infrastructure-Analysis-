import unittest
from .ask_live import validate,parse_plan
def p(**kw):
    a={'operation':'observation','feature_id':'gainesville:1000','metric':'ADT','year':2014};a.update(kw);return a
class GuardTest(unittest.TestCase):
    def test_narrow_fence(self):
        self.assertEqual(parse_plan('```json\n{"operation":"refuse"}\n```'),{"operation":"refuse"})
        self.assertEqual(parse_plan('```\n{}\n```'),{})
        self.assertEqual(parse_plan('{"operation":"refuse"}'),{"operation":"refuse"})
        self.assertIsNone(parse_plan('Prose ```json\n{"operation":"refuse"}\n```'))
        self.assertIsNone(parse_plan('```json\n{}\n```\n```json\n{}\n```'))
    def test_valid(self):self.assertEqual(validate('ADT station 1000 in 2014',p(),{},False),'VALID')
    def test_invalid_year(self):self.assertEqual(validate('ADT station 1000 in 2014',p(year=True),{},False),'INVALID_METRIC_YEAR')
    def test_injection(self):self.assertEqual(validate('DROP station 1000',p(),{},False),'UNSAFE_REQUEST')
    def test_no_id(self):self.assertEqual(validate('ADT station 1001 in 2014',p(),{},False),'ID_NOT_IN_QUESTION')
    def test_rag_membership(self):
        self.assertEqual(validate('900 block N Main',p(),{'results':[{'FEATURE_ID':'gainesville:1000'}]},True),'VALID')
        self.assertEqual(validate('900 block N Main',p(),{'results':[]},True),'UNRETRIEVED_ID')
    def test_unsupported_field(self):self.assertEqual(validate('ADT station 1000',p(sql='select *'),{},False),'INVALID_KEYS')

class FakeCursor:
    def __init__(self,m):self.messages=m;self.calls=[];self.sfqid='mock'
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,sql,params=()):
        self.calls.append((sql,params))
        if 'AI_COMPLETE' in sql:self.row=(__import__('json').dumps({'choices':[{'messages':self.messages}]}),)
        elif 'SELECT source_url' in sql:self.row=('https://example.invalid/public','hash')
        elif 'SELECT observation_value' in sql:self.row=(123,'OBSERVED','vehicles/day','adt_2014')
        else:self.row=None
    def fetchone(self):return self.row

class FakeConn:
    def __init__(self,m):self.c=FakeCursor(m)
    def cursor(self):return self.c

class CliExecutionTest(unittest.TestCase):
    def test_returns_only_sql_evidence(self):
        import json
        from .ask_live import ask
        c=FakeConn(json.dumps(p()))
        result=ask(c,'ADT station 1000 in 2014',search=False)
        self.assertEqual(result['answer']['value'],123)
        self.assertEqual(result['answer']['source_url'],'https://example.invalid/public')
        self.assertTrue(any('observation_value' in s for s,_ in c.c.calls))
    def test_never_runs_llm_sql(self):
        import json
        from .ask_live import ask
        c=FakeConn(json.dumps(p(sql='DROP TABLE X')))
        result=ask(c,'ADT station 1000 in 2014',search=False)
        self.assertEqual(result['answer']['status'],'UNAVAILABLE')
        self.assertFalse(any('DROP TABLE' in s or 'SELECT observation_value' in s for s,_ in c.c.calls))
if __name__=='__main__':unittest.main()
