"""只用硬件来宾、已知条件与公开事件测试群体实验。"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from capsule import advance
from collective import HEADER, audit_rows, decode, mode, paired, run, trial
from collective_results import contrast, first_switch, read
from isolate import build, isolated
from study import initial, landscape


class Collective(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off = build(collective=True)
        cls.on = build(collective=True, observe=True)
        cls.legacy = build(continuity=True)

    def test_no_fallback_and_modes(self):
        with patch("isolate._platform", side_effect=RuntimeError("不可用")):
            with self.assertRaisesRegex(RuntimeError, "不可用"):
                trial(self.on, 0, 3, 0)
        for size, arm in [(4, 0), (100, 3), (3, -1)]:
            with self.assertRaises(ValueError):
                mode(size, arm)
        with self.assertRaises(ValueError):
            build(collective=True, continuity=True)
        for config, ticks in [(3, 96), (4, 95), (7, 96)]:
            raw = isolated(self.on, 0, config, ticks)
            self.assertEqual(raw, bytes(65536))

    def test_single_member_matches_legacy_continuity(self):
        # 只有一个对外身份时，两种写法的受益人相同。
        for seed in (0, 17, 2**32-1):
            old = initial(seed, 0)
            packet = None
            expected = []
            for end, shift, rule in [(16, 0, 1), (32, 3, 1), (96, 3, 2)]:
                state = old[:]
                if end == 32:
                    state[5] = landscape(seed ^ 0xa5a5a5a5)
                old, rows, packet = advance(self.legacy, seed, 1, end, [seed], old, packet,
                                            (state, shift, rule, 0, {}, False), end == 16)
                for r in rows:
                    expected.append([r[2], min(r[3], 2), *r[4:7], *r[8:12], 0, 0])
            self.assertIsNone(packet)
            for arm in range(3):
                self.assertEqual(trial(self.on, seed, 1, arm), expected)

    def test_paired_execution(self):
        choices = lower = 0
        for size in (3, 100):
            for seed in (0, 17, 101, 2**32-1):
                arms = []
                for arm in range(3):
                    rows = trial(self.on, seed, size, arm)
                    arms.append(rows)
                    self.assertEqual(rows, trial(self.on, seed, size, arm))
                    self.assertEqual([r[:9]+[0, 0] for r in rows], trial(self.off, seed, size, arm, False))
                    self.assertEqual(len(rows), 48+sum(r[5] for r in rows))
                    self.assertEqual(rows[-1][6], 0)
                    if arm == 2:
                        choices += sum(r[9] for r in rows)
                        lower += sum(r[10] for r in rows)
                paired(arms)
        self.assertGreater(choices, lower)
        self.assertGreater(lower, 0)

    def test_bad_reports(self):
        data = isolated(self.on, 17, mode(100, 1), 96)
        for offset in (0, 4, 8, 12, 16, 20, 24, HEADER.size+6, HEADER.size+9,
                       HEADER.size+11, 65535):
            changed = bytearray(data)
            changed[offset] ^= 1
            with self.assertRaises(ValueError):
                decode(changed, 17, 100, 1, True)
        rows = trial(self.on, 17, 100, 2)
        r = next(r for r in rows if r[1] == 1)
        self.assertEqual(r[3:5], [0, 0])
        r[4] = 1
        with self.assertRaises(ValueError):
            audit_rows(17, 100, 2, rows)

    def test_prefix_and_switch(self):
        arms = [trial(self.on, 17, 100, i) for i in range(3)]
        bad = deepcopy(arms)
        bad[2][0][0] += 1
        with self.assertRaises(ValueError):
            paired(bad)
        r = next(r for r in arms[2] if r[10])
        r[10] = 0
        with self.assertRaises(ValueError):
            audit_rows(17, 100, 2, arms[2])

    def test_bad_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"无效试验"
            with self.assertRaises(ValueError):
                run(p, 2**32-1, 2, False)
            self.assertFalse(p.exists())

    def test_summary_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"群体"
            run(p, 11, 2, True)
            info, records, changes = read(p)
            self.assertEqual(len(changes), 4)
            self.assertEqual(info["每侧轨迹"], 12)
            self.assertEqual(len(records), 6)
            self.assertEqual(sum(r["寿命"] for b in records.values() for r in b), info["每侧周期"])
            with self.assertRaises(FileExistsError):
                run(p, 11, 2, False)
            log = p/"外部事件.jsonl"
            with log.open("ab") as f:
                f.write(b"\n")
            with self.assertRaises(ValueError):
                read(p)
        self.assertEqual(contrast([0, 0])["上界"], 0)
        self.assertEqual(contrast([1, 2, -3])["均差"], 0)
        self.assertEqual(contrast([7])["下界"], "")

    def test_refused_write_has_no_value(self):
        vote = [[10, 2, 5, 9, 0, 0, 47, 48, 0, 1, 0]]
        other = [[10, 1, 63, 0, 0, 0, 47, 48, 0, 1, 1]]
        self.assertEqual(first_switch(vote, vote)["首次改选周期"], "")
        self.assertEqual(first_switch(vote, other)["同获准时表决写零"], "")
        self.assertEqual(first_switch(vote, other)["同获准时探索写零"], "")
        other[0][1:5] = [2, 9, 7, 4]
        self.assertEqual(first_switch(vote, other)["同获准时表决写零"], 1)
        self.assertEqual(first_switch(vote, other)["同获准时探索写零"], 0)


if __name__ == "__main__":
    unittest.main()
