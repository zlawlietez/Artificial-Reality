"""用合成公开记录、固定对照和隔离来宾验证双向传递。"""
from copy import deepcopy
from collections import Counter, defaultdict
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import exchange as ex
import exchange_cut as cut
import exchange_results as results
from isolate import build, isolated
import lineage as ln
import protocol as pr


def clip(value, paid=False, lane=0):
    return ex.Clip(bytes((2, 3, value, 4))*3, paid, 0, lane)


def windows():
    rows = [[t, 0, 1, 2, 3, 4, t+1, 0, 0, 47-t, 48, 0, 0, 0] for t in range(48)]
    rows[14][8] = 8
    return rows


class Filter(unittest.TestCase):
    def test_priority_capacity_and_random(self):
        lesson = ex.Lesson((), 0)
        rows = windows()
        first = next(ex.fresh(rows, 0, 0))
        self.assertTrue(first.paid)
        self.assertEqual(len(first.data), 12)
        n, mixed = set(), set()
        for seed in range(48):
            select = lambda arm: ex.choose(seed, 0, 0, arm, lesson, rows)
            a, b, c = select(2), select(3), select(4)
            self.assertEqual(len(a), len(c))
            self.assertEqual(b, (first,))
            self.assertEqual(c[0], first)
            self.assertEqual(c, select(4))
            self.assertLessEqual(len(c), 2)
            n.add(len(c))
            mixed.add(first in a)
        self.assertEqual(n, {1, 2})
        self.assertEqual(mixed, {True, False})
        rows[-1][9] = 2
        with self.assertRaises(ValueError):
            ex.choose(1, 0, 0, 4, lesson, rows)

    def test_old_credit_expires_and_can_return(self):
        rows = windows()
        rows[14][8] = 0
        old = ex.Lesson((clip(1, True),), 0)
        self.assertEqual(ex.review(old, rows), [(True, False)])
        self.assertEqual(ex.choose(1, 1, 0, 3, old, rows), ())
        unknown = ex.Lesson((clip(1),), 0)
        rows[0][8] = 8
        self.assertEqual(ex.review(unknown, rows), [(True, True)])
        self.assertEqual(ex.choose(1, 1, 0, 3, unknown, rows), (clip(1, True),))
        rows[0][4] = 2
        self.assertEqual(ex.review(unknown, rows), [(False, False)])

    def test_matched_routes_and_removal(self):
        plans = list(range(4))
        offers = [(clip(i+1, True, i), clip(i+5, False, i)) for i in range(4)]
        for m in (4, 5, 6, 7):
            lessons = ex.route(offers, plans, m)
            for lane, lesson in enumerate(lessons):
                self.assertEqual(lesson.plan, (lane-1)%4 if m in (5, 7) else lane)
                self.assertEqual(lesson.slots[0], offers[lane][0])
                self.assertEqual(lesson.slots[1], offers[lane-1 if m in (6, 7) else lane][1])
                self.assertEqual(len(lesson.tape()), 48)
                self.assertEqual(cut.mask(lesson), ex.Lesson((offers[lane][0],), lesson.plan).tape())
        self.assertEqual(ex.route([(), (), (), offers[0]], plans, 6)[0].slots, ())
        self.assertEqual(ex.route([(clip(5),), (), (), (clip(7, True),)], plans, 6)[0].slots,
                         (clip(5),))

    def test_first_grant_after_two_transfers(self):
        history, counts = {}, Counter()
        lesson = ex.Lesson((clip(1),), 0)
        rows = windows()
        cut.ancestors(history, lesson, 1, 0, rows, counts)
        rows[0][8] = 8
        cut.ancestors(history, lesson, 2, 0, rows, counts)
        cut.ancestors(history, ex.Lesson((clip(1, True),), 0), 3, 0, rows, counts)
        cut.ancestors(history, lesson, 4, 0, rows, counts)
        self.assertEqual(counts["跨至少两代从未获奖"], 1)
        self.assertEqual(counts["跨至少两代首次获奖"], 1)
        self.assertEqual(counts["跨至少三代首次获奖"], 0)
        with self.assertRaisesRegex(ValueError, "中断"):
            cut.ancestors(history, lesson, 6, 0, rows, counts)
        self.assertEqual(cut.independent_matches(lesson, rows), set())
        rows[14][6] = 1
        self.assertEqual(cut.independent_matches(lesson, rows), {(0, 14, 3, 1, 8)})
        rows[14][8] = 0
        self.assertEqual(cut.independent_matches(lesson, rows), set())

    def test_balanced_regimes(self):
        for seed, seq in enumerate(("00000000", "00110011", "00001111")):
            self.assertEqual("".join(str(ex.regime(seed, g)) for g in range(8)), seq)
            self.assertTrue(all(ex.regime(seed, g)!=ex.regime(seed+3, g) for g in range(8)))
            self.assertEqual(sorted(ex.patterns(seed)), list(range(4)))
        for seed, gen in ((-1, 0), (2**27, 1), (5, 8)):
            with self.assertRaises(ValueError):
                ex.regime(seed, gen)


class Hardware(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = ex.images()

    def test_modes_and_audit(self):
        with self.assertRaises(ValueError):
            build(exchange=True, lineage=True)
        with self.assertRaises(ValueError):
            build(exchange=True, experience=True)
        with patch("isolate._platform", side_effect=RuntimeError("无硬件")):
            with self.assertRaisesRegex(RuntimeError, "无硬件"):
                ex.trial(self.img[0], 1, 0, 0, ln.EMPTY)
        for config, ticks in ((10, 96), (0, 95)):
            self.assertEqual(isolated(self.img[0], 0, config, ticks), bytes(65536))
        for seed in (0, 3, 2**27-1):
            tape = ex.Lesson((clip(17),), 1).tape()
            rows = pr.pair(ex.trial, self.img, 2, seed, 1, 3, tape)
            self.assertFalse(any(r[13] for r in rows[12:]))
            self.assertEqual(len(rows), 48+sum(r[8] for r in rows))
            for t, pos in ((0, 8), (12, 13), (24, 9)):
                bad = deepcopy(rows)
                bad[t][pos] ^= 1
                with self.assertRaises(ValueError):
                    ln.audit(seed*4+3, 1, tape, bad, exchange=True, reverse=ex.regime(seed, 1))

    def test_all_arms_and_forks(self):
        seed = 103
        entries = ex.sample(self.img, seed)
        self.assertEqual((len(entries), ex.SIZE), (272, 272))
        donors = defaultdict(Counter)
        groups = results.rebuild(seed, entries, donors)
        for a in (4, 5, 6, 7):
            self.assertEqual(sum(v["个体数"] for (_, k), v in donors.items() if k==a), 4)
        self.assertEqual({key for key, a in donors if a==4}, {key for key, a in donors if a==5})
        self.assertEqual(len(groups), 68)
        total = results.combine(groups, 4, "后七代")
        self.assertEqual(total["个体数"], 28)
        self.assertEqual(results.combine(groups, 3, "后七代")["未获奖片段"], 0)
        for a in ex.FORKS:
            self.assertEqual(groups[4, 7, False]["片段数"], groups[a, 7, True]["片段数"])
        self.assertEqual(groups[5, 7, True]["片段变化"], 0)
        self.assertEqual(groups[6, 7, True]["顺序变化"], 0)
        out = cut.compare(self.img, seed, entries)
        self.assertEqual(sum(x["个体数"] for x in out), 28)
        self.assertEqual(sum(x["独立原样获奖"] for x in out), total["未奖独立重现得奖"])
        self.assertLessEqual(sum(x["跨至少两代首次获奖"] for x in out), total["未奖后得奖"])
        stats, pairs = results.summarize(1, "全部", [groups])
        self.assertEqual(len(stats), 77)
        self.assertTrue(all(set(x)==set(stats[0]) for x in stats))
        self.assertTrue(all(x["增"]+x["平"]+x["减"]==1 for x in pairs))
        for x in stats:
            self.assertGreaterEqual(x["未获奖片段"], x["未奖后得奖"])
            self.assertGreaterEqual(x["未奖后得奖"], x["新片段改规则原未达标转得奖"])
        entries[0][0] = 1
        with self.assertRaisesRegex(ValueError, "错序"):
            results.rebuild(seed, entries)

    def test_independent_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                pr.run(root/"非法", 0, 1, self.img, ex.sample, ex.SIZE, workers=5)
            self.assertFalse((root/"非法").exists())
            self.assertEqual(list(pr.samples(2, 3, 2, pow, 2)), list(pr.samples(2, 3, 2, pow, 1)))
