from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import gpu_info


class Hardware(unittest.TestCase):
    def test_multiple_adapters(self):
        with patch.object(sys, 'platform', 'win32'), patch.object(gpu_info, '_windows_ids', return_value=[
                '8086', '1002', '10de', '1002']):
            self.assertEqual(gpu_info.detect(), ['nvidia', 'amd'])

    def test_apple(self):
        with patch.object(sys, 'platform', 'darwin'), patch('platform.machine', side_effect=['arm64', 'x86_64']):
            self.assertEqual(gpu_info.detect(), ['apple'])
            self.assertEqual(gpu_info.detect(), [])

    def test_only_display_controllers(self):
        with tempfile.TemporaryDirectory() as tmp:
            for code, vendor in [('0x030200','0x1002'), ('0x040300','0x10de')]:
                folder = Path(tmp)/code
                folder.mkdir()
                (folder/'class').write_text(code)
                (folder/'vendor').write_text(vendor)
            self.assertEqual(list(gpu_info._linux_ids(Path(tmp))), ['1002'])
