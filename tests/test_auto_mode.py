import json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, 'src')
import auto_mode

class AutoModeTests(unittest.TestCase):
 def test_turbo_is_bounded(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'auto-mode.json'
   p.write_text(json.dumps({'auto_turbo':{'enabled':True,'max_parallel_tasks':99,'default_timeout_seconds':99999}}))
   profile=auto_mode.turbo_profile(Path(d))
   self.assertLessEqual(profile['max_parallel_tasks'],4)
   self.assertEqual(profile['default_timeout_seconds'],3600)

 def test_safe_card_requires_all_explicit_metadata(self):
  with tempfile.TemporaryDirectory() as d:
   good={'operation':'read','risk_level':'low','workspace_scoped':True,'destructive':False,'read_only':True}
   self.assertTrue(auto_mode.evaluate_auto_approval(good,Path(d))['allow'])
   for key in ('risk_level','workspace_scoped','read_only','destructive'):
    bad=dict(good); bad.pop(key)
    self.assertFalse(auto_mode.evaluate_auto_approval(bad,Path(d))['allow'])
 def test_destructive_never_auto_allowed(self):
  with tempfile.TemporaryDirectory() as d:
   bad={'operation':'read','risk_level':'low','workspace_scoped':True,'destructive':True,'read_only':True}
   self.assertFalse(auto_mode.evaluate_auto_approval(bad,Path(d))['allow'])

 def test_disabled_turbo_is_single_worker(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'auto-mode.json'
   p.write_text(json.dumps({'auto_turbo':{'enabled':False,'max_parallel_tasks':4}}))
   self.assertEqual(auto_mode.turbo_profile(Path(d))['max_parallel_tasks'],1)

 def test_malformed_turbo_config_falls_back_safely(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'auto-mode.json'
   p.write_text(json.dumps({'auto_turbo':{'enabled':True,'max_parallel_tasks':'bad'}}))
   self.assertGreaterEqual(auto_mode.turbo_profile(Path(d))['max_parallel_tasks'],1)
 def test_audit_is_written(self):
  with tempfile.TemporaryDirectory() as d:
   auto_mode.audit_event(Path(d),'auto_allow','task123456','explicit_low_risk_read_only_read')
   p=Path(d)/auto_mode.AUDIT_NAME
   self.assertTrue(p.exists())
   self.assertEqual(json.loads(p.read_text())['event'],'auto_allow')

if __name__=='__main__':
 unittest.main()
