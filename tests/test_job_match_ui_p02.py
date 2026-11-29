import shutil
import subprocess
import unittest
from pathlib import Path


NODE = shutil.which('node')


class JobMatchUITests(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js is required for the Web JavaScript rendering test')
    def test_browser_renderer_shows_conditions_and_keeps_fetch_receipt(self):
        result = subprocess.run(
            [NODE, str(Path(__file__).with_name('job_match_ui.test.cjs'))],
            capture_output=True, text=True, encoding='utf-8', timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
