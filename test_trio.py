"""外部账目、输入边界和隔离检验。不装载或导出个体状态。"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import feedback as fb
import imitation as im
from isolate import build, isolated
import joint as jt
import lineage as ln
from lineage_cut import check
import protocol as pr
import trio_results as tr


class SeparateExperiments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.echo = fb.images()
        cls.family = ln.images()
        cls.pairs = jt.images()

    def test_boundaries(self):
        for c in (dict(feedback=True, lineage=True), dict(signals=True, joint=True),
                  dict(joint=True, feedback=True), dict(imitation=True, lineage=True),
                  dict(feedback=True, experience=True)):
            with self.assertRaises(ValueError):
                build(**c)
        for image, bad in [(self.echo[0], 3), (self.family[0], 16), (self.pairs[0], 4)]:
            self.assertEqual(isolated(image, 1, bad, 96), bytes(65536))
            self.assertEqual(isolated(image, 1, 0, 95), bytes(65536))
        for data in (bytes(), bytes(4097), bytearray(3)):
            with self.assertRaises(ValueError):
                pr.Stimulus(data)
        with patch("isolate._platform", side_effect=RuntimeError("未启用")):
            with self.assertRaisesRegex(RuntimeError, "未启用"):
                fb.trial(self.echo[0], 1, 0, 2, im.BLANK)
            with self.assertRaisesRegex(RuntimeError, "未启用"):
                ln.trial(self.family[0], 1, 0, ln.EMPTY)
            with self.assertRaisesRegex(RuntimeError, "未启用"):
                jt.trial(self.pairs[0], 1, 0, 0)

    def test_feedback(self):
        seed = 41
        entries = fb.sample(self.echo, seed)
        stats, pairs = tr.feedback_case(seed, entries)
        self.assertEqual((len(stats), len(entries)), (30, 31))
        self.assertTrue(pairs)
        rows = {(m, a):rs for m, a, rs in entries}
        for a in fb.ARMS:
            for m in fb.MODES:
                r = rows[m, a]
                self.assertEqual(len(r), 48+sum(x[8] for x in r))
                self.assertFalse(any(x[13] for x in r[12:]))
                if m < 4:
                    self.assertEqual(r[11][9:11], [36, 0])
                else:
                    self.assertEqual(r[11][9]+r[11][10], 84)
                self.assertEqual([x[13] for x in r[:12]], [x[13] for x in rows[0, a][:12]])
        self.assertTrue(any(x[14] for x in rows[1, 6]))
        self.assertEqual(rows[1, 6][0], rows[2, 6][0])
        for t, j in ((0, 14), (14, 13), (0, 8), (12, 10)):
            bad = deepcopy(rows[0, 2])
            bad[t][j] += 1
            with self.assertRaises(ValueError):
                fb.audit(seed, 0, 2, im.BLANK, bad)

    def test_lineage_inputs(self):
        for gen, bad in ((0, bytes([1, 16, 0, 0])*12), (1, bytes([1, 16, 3, 0])*12),
                         (2, bytes([2, 16, 3, 0])*12), (2, bytes(47))):
            with self.assertRaises(ValueError):
                ln.check_input(gen, bad)
        parent = ln.trial(self.family[0], 97, 0, ln.EMPTY)
        tapes = [ln.transmit(97, 1, a, parent) for a in range(4)]
        self.assertEqual(tapes[0], ln.EMPTY)
        self.assertFalse(any(tapes[2][3::4]))
        def frames(data):
            return [data[j:j+4] for j in range(0, 48, 4)]
        self.assertEqual(sorted(frames(tapes[1])), sorted(frames(tapes[2])))
        self.assertEqual([v[:3] for v in frames(tapes[3])], [v[:3] for v in frames(tapes[2])])
        self.assertEqual(list(tapes[3][3::4]), [r[5] for r in parent[12:24]])
        parent[-1][9] = 1
        with self.assertRaises(ValueError):
            ln.transmit(97, 1, 3, parent)

    def test_shifted_bank_and_cut(self):
        entries = ln.sample(self.family, 97)
        self.assertEqual(len(entries), 32)
        for arm, g, rows in entries:
            self.assertEqual(rows[11][9:11], [36, 0])
            self.assertFalse(any(r[13] for r in rows[12:]))
            self.assertTrue(all(r[4]//16 == int(t>=24) for t, r in enumerate(rows) if r[3]>=2))
        counts = check(self.family, 97, entries)
        self.assertEqual(counts[2, 2, "可检验"], 6)
        bad = deepcopy(entries)
        bad[8][-1][0][2] += 1
        with self.assertRaises(ValueError):
            tr.lineage_case(97, bad)
        with self.assertRaises(ValueError):
            ln.identity(2**29, 0)

    def test_joint_probe(self):
        episodes = [jt.questions(79, j) for j in range(4)]
        self.assertEqual(len({d[:23]+d[24:] for d in episodes}), 1)
        self.assertEqual([jt.target(d[23]) for d in episodes], [0, 1, 1, 0])
        self.assertEqual(len({d[23]>>2 for d in episodes}), 1)
        entries = jt.sample(self.pairs, 79)
        stats, _ = tr.joint_case(79, entries)
        for m in (0, 2, 3):
            self.assertEqual(stats[jt.NAMES[m], "末题"]["平衡正确率"], .5)
            self.assertEqual(stats[jt.NAMES[m], "末题"]["两侧均能改变输出"], 0)
        for m in jt.NAMES:
            self.assertLessEqual(stats[m, "末题"]["实际正确"], stats[m, "末题"]["实际作答"])
        arms = [deepcopy(x[-1]) for x in entries[:4]]
        arms[1][47][1] = (arms[1][47][1]+1)%3
        with self.assertRaisesRegex(ValueError, "泄露"):
            jt.paired(0, arms)
        arms[1][2][0] ^= 1
        with self.assertRaisesRegex(ValueError, "历史"):
            jt.paired(0, arms)
        for t, j in ((0, 1), (1, 2), (1, 3), (1, 4)):
            rows = deepcopy(entries[0][-1])
            rows[t][j] ^= 1
            with self.assertRaises(ValueError):
                jt.audit(79, 0, rows)

    def test_batch_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            folder = p/"信息整合-1"
            pr.run(folder, 31, 2, self.pairs, jt.sample, jt.SIZE)
            tr.analyze(p, jt, [1], p/"表")
            self.assertTrue((p/"表"/"信息整合配对.csv").is_file())
            with self.assertRaisesRegex(ValueError, "重叠"):
                tr.analyze(p, jt, [1, 1], p/"表")
            with (folder/"外部事件.jsonl").open("ab") as f:
                f.write(b"!")
            with self.assertRaisesRegex(ValueError, "摘要"):
                list(pr.read(folder, jt.SIZE))


if __name__ == "__main__":
    unittest.main()
