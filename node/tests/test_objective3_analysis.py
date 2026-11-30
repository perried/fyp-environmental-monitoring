"""Adversarial capture checks: equal counts must not conceal missing/duplicate data."""
import copy
import json
from pathlib import Path
import unittest
from analyze_objective3 import analyze

class CaptureValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path(__file__).resolve().parents[1]/'evaluation/objective3/host-wire.jsonl'
        cls.records=[json.loads(line) for line in path.read_text().splitlines()
                     if json.loads(line)['trial']=='ramp']

    def test_real_serialization_classifies(self):
        result=analyze(self.records,3600,2)
        self.assertTrue(all(row['complete'] and row['correct_classification'] for row in result.values()))

    def test_equal_count_duplicate_cannot_mask_missing_sample(self):
        rows=copy.deepcopy(self.records)
        raw=[i for i,r in enumerate(rows) if r['topic'].endswith('/raw')]
        rows[raw[1]]=copy.deepcopy(rows[raw[0]])
        with self.assertRaises(AssertionError):analyze(rows,3600,2)

    def test_partial_window_is_not_complete(self):
        rows=copy.deepcopy(self.records)
        item=next(r for r in rows if r['topic'].endswith('/agg60'))
        body=json.loads(item['payload']);body['n']=11;item['payload']=json.dumps(body)
        with self.assertRaises(AssertionError):analyze(rows,3600,2)

    def test_nonfinite_is_rejected(self):
        rows=copy.deepcopy(self.records)
        item=next(r for r in rows if r['topic'].endswith('/raw'))
        body=json.loads(item['payload']);body['temp']=float('nan');item['payload']=json.dumps(body)
        with self.assertRaises(AssertionError):analyze(rows,3600,2)

    def test_wrong_node_is_rejected(self):
        rows=copy.deepcopy(self.records)
        body=json.loads(rows[0]['payload']);body['node']='OTHER';rows[0]['payload']=json.dumps(body)
        with self.assertRaises(AssertionError):analyze(rows,3600,2)

    def test_plausible_but_wrong_aggregate_is_rejected(self):
        rows=copy.deepcopy(self.records)
        item=next(r for r in rows if r['topic'].endswith('/agg60'))
        body=json.loads(item['payload'])
        body['t_avg']=body['t_min'] # still ordered, but not the true arithmetic mean
        item['payload']=json.dumps(body)
        with self.assertRaises(AssertionError):analyze(rows,3600,2)

if __name__=='__main__':unittest.main()
