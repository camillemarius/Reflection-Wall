import json
import os
import tempfile
import unittest
from unittest import mock

from app.driver.display.wall_display import WallDisplay


class FakeBus:
    def write_byte(self, addr, value):
        pass

    def write_i2c_block_data(self, addr, cmd, data):
        pass


class RecordTest(unittest.TestCase):
    def test_off_without_setting(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            d = WallDisplay(bus=FakeBus())
            d.start()
            d.show_cells([1] * 96)
            self.assertIsNone(d._record_path)

    def test_writes_each_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wand.jsonl")
            with mock.patch.dict(os.environ, {"WAND_MITSCHNITT": path}):
                d = WallDisplay(bus=FakeBus())
                d.start()
                d.show_cells([5] * 96)
            lines = [json.loads(line) for line in open(path, encoding="utf-8")]
            self.assertEqual(lines[-1]["c"], [5] * 96)
            self.assertEqual(len(lines), 2)  # start() leert die Anzeige, dann das Bild


if __name__ == "__main__":
    unittest.main()
