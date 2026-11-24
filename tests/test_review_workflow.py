import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import review_state
import gate_review
import dashboard

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'state.json'
        self.item = {'id':'E-1','summary':'<script>alert(1)</script>', 'source':'review.md:10',
                     'decision':'采纳','revision':'已修改','review':'待复核',
                     'evidence':'材料缺口','history':[]}
        self.path.write_text(json.dumps({'schema_version':1,'items':[self.item]},ensure_ascii=False),encoding='utf-8')
    def tearDown(self):
        self.tmp.cleanup()
    def test_pending_review_and_missing_evidence_are_independent(self):
        obj, sha = review_state.load(self.path)
        result = review_state.render(obj, sha, self.path)
        self.assertIn('待复核', result); self.assertIn('材料缺口', result)
        self.assertIn('&lt;script&gt;', result); self.assertNotIn('<script>alert(1)</script>', result)
    def test_change_preserves_history_and_rejects_stale_writer(self):
        _, old = review_state.load(self.path)
        new = review_state.change(self.path,'E-1',['decision=撤回'],'原文反证',old)
        obj, _ = review_state.load(self.path)
        self.assertEqual(obj['items'][0]['decision'],'撤回')
        self.assertEqual(obj['items'][0]['history'][0]['before'],{'decision':'采纳'})
        with self.assertRaises(ValueError): review_state.change(self.path,'E-1',['review=通过'],'旧快照',old)
        self.assertEqual(review_state.load(self.path)[1],new)
    def test_duplicate_ids_are_rejected(self):
        self.path.write_text(json.dumps({'schema_version':1,'items':[self.item,self.item]},ensure_ascii=False),encoding='utf-8')
        with self.assertRaises(ValueError): review_state.load(self.path)
    def test_legacy_landed_but_pending_is_not_closed(self):
        ledger='| ID | 摘要 | 状态 |\n|---|---|---|\n| E-1 | 说明 | 已落地待复评 |\n'
        items=dashboard.parse_markdown_tables(ledger)
        self.assertEqual(items[0]['status_category'],'IN_PROGRESS')
        self.assertIsNone(dashboard.analyze_ledger(items)['convergence_rate'])
    def test_preflight_accepts_minimal_input(self):
        data=gate_review.load({'chapter':'03','proposed_changes':[]},'pre')
        self.assertEqual(gate_review.adjudicate(data,'pre')['verdict'],gate_review.PASS)
    def test_preflight_can_fix_open_defects_but_post_still_fails(self):
        data={'chapter':'03','proposed_changes':[{'id':'E-1','authorized':True}],
              'hard_errors_open':['E-1'],'ledger_triggered_unchecked':[],
              'multi_version_repo':True,'two_versions_synced':False,
              'gates':{k:'not_run' for k in gate_review.REQUIRED_GATES},'verdict_pending_items':[]}
        self.assertEqual(gate_review.adjudicate(copy.deepcopy(data),'pre')['verdict'],gate_review.PASS)
        self.assertEqual(gate_review.adjudicate(copy.deepcopy(data),'post')['verdict'],gate_review.FAIL)
        data['proposed_changes'][0]['authorized']=False
        self.assertEqual(gate_review.adjudicate(data,'pre')['verdict'],gate_review.FAIL)

if __name__ == '__main__': unittest.main()
