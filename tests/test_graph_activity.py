from pathlib import Path
import shutil,subprocess,unittest
class GraphActivity(unittest.TestCase):
 def test_evidence_motion_and_camera_contract(self):
  node=shutil.which('node')
  if not node:self.skipTest('Node unavailable')
  r=subprocess.run([node,str(Path(__file__).with_name('graph_activity_contract.cjs'))],capture_output=True,text=True,timeout=10)
  self.assertEqual(r.returncode,0,r.stderr)

 def test_cross_project_receipt_boundaries(self):
  r=subprocess.run(['node',str(Path(__file__).with_name('graph_relationships_contract.cjs'))],capture_output=True,text=True,timeout=10)
  self.assertEqual(r.returncode,0,r.stderr)
