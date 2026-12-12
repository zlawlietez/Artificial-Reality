"""所有来宾代码均在临时硬件分区内执行。"""
import unittest
from unittest.mock import patch

from audit import HEADER, audit, available
from isolate import build, isolated
from run import experiment


class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = build()

    def run_one(self, mode=1, ticks=128, seed=17):
        return experiment(self.image, seed, mode, ticks)

    def test_no_fallback(self):
        with patch("isolate._platform", side_effect=RuntimeError("不可用")):
            with self.assertRaisesRegex(RuntimeError, "不可用"):
                self.run_one()

    def test_bounds(self):
        for seed, mode, ticks in [(-1, 0, 1), (2**32, 0, 1), (1, 8, 1),
                                  (1, 32, 1), (1, 0, 0), (1, 0, 257)]:
            with self.assertRaises(ValueError):
                isolated(self.image, seed, mode, ticks)

    def test_partition_boundary(self):
        # 固定的最小来宾，分别请求未映射页、写入代码页、端口输出。
        for probe, reason in [(b"\x8b\x00\xf4", 1),
                              (b"\xc6\x05\xf9\xff\xff\xff\x00\xf4", 1),
                              (b"\xe6\x80\xf4", 2)]:
            with self.assertRaisesRegex(RuntimeError, f"原因编号 {reason}，"):
                isolated(probe, 0, 0, 1)

    def test_empty_report_rejected(self):
        raw = isolated(b"\xf4", 0, 0, 1)
        self.assertEqual(raw, bytes(65536))
        with self.assertRaises(ValueError):
            audit(raw, 0, 0, 1)

    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "原因编号 8193，"):
            isolated(b"\xeb\xfe", 0, 0, 1)

    def test_reproduce(self):
        for seed in (0, 2**32-1):
            a = self.run_one(15, 256, seed)
            self.run_one(3, 1, seed)
            self.assertEqual(a, self.run_one(15, 256, seed))

    def test_prefix(self):
        full = self.run_one(11)
        for t in (1, 7, 24, 47):
            short = self.run_one(11, t)
            self.assertEqual(short["事件"], [e for e in full["事件"] if e["时刻"] < t])

    def test_starvation(self):
        for mode in (16, 17, 18, 19, 30, 31):
            r = self.run_one(mode)
            self.assertEqual(r["步数"], 48)
            self.assertEqual(r["延寿合计"], 0)
            self.assertFalse(any(r["剩余寿命"]))
            self.assertEqual(r["个体周期合计"], 144 if mode & 2 else 48)

    def test_drive(self):
        a, b = self.run_one(16), self.run_one(17)
        self.assertEqual(a["初态"], b["初态"])
        self.assertFalse(any(e["扰动"] for e in a["事件"]))
        self.assertEqual([e["时刻"] for e in b["事件"] if e["扰动"]],
                         [8, 16, 20, 24, 28] + list(range(32, 48)))
        self.assertEqual(a["事件"][:8], b["事件"][:8])

    def test_access(self):
        self.assertTrue(available(7, 32))
        self.assertFalse(available(7, 16))
        self.assertFalse(available(0, 48))
        events = self.run_one(3)["事件"]
        self.assertTrue(any(e["操作"] == 1 for e in events))
        self.assertTrue(any(e["操作"] in (2, 3) for e in events))

    def test_transfers_and_budget(self):
        events = []
        for seed in range(8):
            r = self.run_one(11, 256, seed)
            events.extend(r["事件"])
            self.assertLessEqual(r["个体周期合计"], 288)
            self.assertEqual(r["剩余延寿池"] + r["延寿合计"], 144)
        self.assertTrue(any(e["延寿"] and e["接收者"] != e["个体"] for e in events))
        self.assertTrue({1, 2, 4, 8}.issubset({e["延寿"] for e in events}))

    def test_tampering(self):
        raw = isolated(self.image, 7, 3, 100)
        for offset in (0, 8, 80, HEADER.size-1, HEADER.size+8, HEADER.size+11):
            changed = bytearray(raw)
            changed[offset] ^= 1
            with self.assertRaises(ValueError):
                audit(changed, 7, 3, 100)

    def test_all_modes(self):
        for mode in range(32):
            if mode & 8 and not mode & 2:
                continue
            r = self.run_one(mode, 256)
            self.assertTrue(r["回滚一致"])
            self.assertFalse(any(r["剩余寿命"]))


if __name__ == "__main__":
    unittest.main()
