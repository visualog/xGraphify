from pathlib import Path
import subprocess,unittest
ROOT=Path(__file__).resolve().parents[1]
class UIContext(unittest.TestCase):
 def test_observation_calls_routes_and_camera_policy(self):
  result=subprocess.run(['node',str(ROOT/'tests/ui_context_contract.cjs'),str(ROOT/'integration/ui_context.js')],capture_output=True,text=True,timeout=10)
  self.assertEqual(result.returncode,0,result.stderr)
