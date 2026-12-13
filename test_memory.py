"""经验实验的外部可复核性及只读页通路。只使用人工测试向量和硬件来宾。"""
from contextlib import closing
import ctypes as c
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from capsule import _context, _protect, advance
from isolate import build
from memory import Memory, balanced, condition, novel
from memory_results import load, metrics, prefix, verify_plan
from public import MEMORY, validate
from study import initial, landscape


class Design(unittest.TestCase):
    def test_seeds_and_phase_balance(self):
        for first in (0, 11, 2**32-8):
            for stage in range(3):
                self.assertEqual(sorted(balanced(s, stage, first) for s in range(first, first+8)),
                                 list(range(8)))
            for s in range(first, first+8):
                self.assertNotEqual(landscape(s), novel(s))
                for t in (0, 16, 32):
                    a, b, c, d, fixed, varied = [condition(s, i, t, first) for i in range(8, 14)]
                    self.assertEqual(a[0], c[0])
                    self.assertEqual(b[0], d[0])
                    self.assertEqual(a[1], b[1])
                    self.assertEqual(b[1], fixed[1])
                    self.assertEqual(c[1], d[1])
                    self.assertEqual(c[1], varied[1])
                    if t:
                        self.assertNotEqual(a[0], b[0])
                        self.assertTrue(a[4] and b[4] and c[4] and d[4])
                        self.assertFalse(fixed[4] or varied[4])

    def test_conflict_is_hidden_and_matched(self):
        for s in (0, 3, 179):
            for a in range(8):
                stages = [condition(s, a, t, 0) for t in (0, 12, 24, 36)]
                self.assertEqual(len({r[6] for r in stages[1:]}), 1)
                self.assertEqual([(r[1]+12*j) % 8 for j, r in enumerate(stages)], [0, 3, 3, 3])
                self.assertEqual([r[2] for r in stages],
                                 [1, 1, 1, 1] if a in (4, 5) else
                                 [1, 1, 2, 2] if a in (6, 7) else [1, 1, 2, 1])


class MemoryGuest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = build(continuity=True, observe=True, experience=True)

    def test_addressed_choice_synthetic_fixture_only(self):
        # 已知的合成测试向量，无实验体、用户样本或已保存的个体数据参与。
        # 在片内把位置一百从三十一写为九十五，然后读该位置并请求公开写入。
        for policy, load_code, expected in ((3, 129, 95), (4, 1, 95), (4, 129, 31)):
            size = 514 if policy == 4 else 258
            fixture = (c.c_ubyte*size)()
            fixture[:8] = (0, 95, 2, 100, load_code, 100, 12, 0)
            fixture[100] = 31
            state = initial(0, 0)
            state[0], state[1] = 12, [36]
            key = ["仅合成向量", policy, load_code]
            packet = _protect(c.addressof(fixture), size, _context(key, state))
            segment = (state, 7, 1, policy, {}, True)
            _, rows, _ = advance(self.image, 0, 1, 13, key, state, packet, segment, False)
            self.assertEqual(len(rows), 1)
            self.assertEqual((rows[0][2], rows[0][3], rows[0][6]), (4, 2, expected))
            self.assertFalse(any(rows[0][12:]))

    def test_cross_partition_scope_and_page_integrity(self):
        state = initial(77, 0)
        for policy in (3, 4, 5):
            key = ["边界", policy]
            after, _, packet = advance(self.image, 77, 1, 12, key, state, None,
                                       (state, 0, 1, policy, {}, True), True)
            next_state = deepcopy(after)
            next_state[5] = novel(77)
            with self.assertRaises((OSError, ValueError)):
                advance(self.image, 77, 1, 24, ["其他条件", policy], after, packet,
                        (next_state, 7, 1, policy, {}, True), False)
            with self.assertRaises((OSError, ValueError)):
                advance(self.image, 77, 1, 24, key, after, packet[:10],
                        (next_state, 7, 1, policy, {}, True), False)

    def test_replay_and_identity_statistics(self):
        with tempfile.TemporaryDirectory() as temp:
            args = Path(temp), 19, 0, 8, 256, True
            with closing(Memory(*args)) as run:
                run.run(12)
                self.assertEqual(run.db.execute("SELECT count(*) FROM paused").fetchone()[0], 0)
            with closing(Memory(*args)) as run:
                run.run()
                seeds, tracks = load(run.log)
                verify_plan(seeds, tracks)
                self.assertEqual(len(tracks), len(MEMORY)*24)
                for (_, g, arm), parts in tracks.items():
                    n = 3 if g else 1
                    values = metrics(parts)
                    births = 4 if arm == 2 else 3 if 8 <= arm < 12 else 1
                    self.assertEqual(values["个体数"], n*births)
                    self.assertEqual(values["暂停"], n*(births-1))
                    self.assertEqual(values["谱系周期"], len(prefix(parts, 256)))
                    self.assertEqual(len(prefix(parts, 48)), 48*n)
                    self.assertEqual(values["计算量"], 768*n-parts[-1][11][3])
                self.assertEqual(run.db.execute("SELECT count(*) FROM paused").fetchone()[0], 24*11)
                self.assertEqual(run.db.execute(
                    "SELECT count(*) FROM active WHERE packet IS NOT NULL").fetchone()[0], 0)
                self.assertFalse(run.step((0, 0, 1), 256, {}))
                bad = deepcopy(tracks[0, 0, 5][0])
                bad[10][0][16] = 1
                with self.assertRaises(ValueError):
                    validate(bad)
                bad = deepcopy(tracks[0, 0, 3])
                bad[0][10][0][8] ^= 1
                with self.assertRaises(ValueError):
                    metrics(bad)


if __name__ == "__main__":
    unittest.main()
