"""只用公开记录、合成数据和无设备硬件分区测试两个独立入口。"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import collective
import imitation as im
from isolate import build, isolated
from learning_results import analyze, life_test, read, summarize
import signals as sg


class IndependentTrials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = [build(imitation=True, observe=x) for x in (True, False)]
        cls.wire = [build(signals=True, observe=x) for x in (True, False)]
        cls.legacy = build(collective=True, observe=True)

    def test_invalid_config(self):
        for config in (dict(imitation=True, signals=True), dict(collective=True, signals=True),
                       dict(experience=True, imitation=True), dict(continuity=True, signals=True)):
            with self.assertRaises(ValueError):
                build(**config)
        for image in (self.demo[0], self.wire[0]):
            for mode, ticks in ((0, 95), (10, 96)):
                self.assertEqual(isolated(image, 0, mode, ticks), bytes(65536))
        with patch("isolate._platform", side_effect=RuntimeError("无硬件")):
            with self.assertRaisesRegex(RuntimeError, "无硬件"):
                im.trial(self.demo[0], 1, 2)
            with self.assertRaisesRegex(RuntimeError, "无硬件"):
                sg.trial(self.wire[0], 1, 0, 1)

    def test_teacher_and_withdrawal(self):
        for seed in (0, 17, 2**32-1):
            arms = []
            for a in range(len(im.NAMES)):
                tape = im.relay(seed, a, arms)
                rows = im.trial(self.demo[0], seed, a, tape)
                self.assertEqual([r[:12]+[0, 0] for r in rows],
                                 im.trial(self.demo[1], seed, a, tape, False))
                self.assertEqual(rows[11][9:11], [36, 0])
                self.assertFalse(any(r[13] for r in rows[12:]))
                if a < 2:
                    valid = im.audit_rows(seed, a, rows, tape)[2]
                    self.assertEqual([sum(valid[t:t+12]) for t in (12, 24, 36)], [12, 6, 0])
                arms.append(rows)
            self.assertEqual(im.trial(self.demo[0], seed, 3, im.BLANK), arms[2])
            self.assertNotEqual(im.habit(seed, 0), im.habit(seed, 1))
            self.assertEqual([r[13] for r in arms[6][:12]], [r[13] for r in arms[7][:12]])
            for a in (3, 4, 5):
                tape = im.relay(seed, a, arms)
                self.assertFalse(any(tape[::18]+tape[1::18]))
            a, b = [im.relay(seed, i, arms) for i in (6, 7)]
            self.assertEqual(sorted(b[::18]), list(a[::18]))
            self.assertTrue(all(i != j for i, j in zip(a[::18], b[::18])))

    def test_bad_tape_and_record(self):
        for arm, tape in ((3, b"x"*216), (6, im.BLANK), (2, b"x"), (9, im.BLANK)):
            with self.assertRaises(ValueError):
                im.trial(self.demo[0], 0, arm, tape)
        seed = 17
        teacher = im.trial(self.demo[0], seed, 0)
        tape = im.relay(seed, 6, [teacher])
        rows = im.trial(self.demo[0], seed, 6, tape)
        for t, field in ((0, 13), (12, 13), (12, 8), (11, 9)):
            bad = deepcopy(rows)
            bad[t][field] ^= 1
            with self.assertRaises(ValueError):
                im.audit_rows(seed, 6, bad, tape)
        bad = bytearray(tape)
        bad[1] ^= 1
        with self.assertRaises(ValueError):
            im.check_input(6, bytes(bad))

    def test_first_frame_and_cutoff(self):
        changed = 0
        for seed in (0, 17, 2**32-1):
            for view in range(2):
                arms = [sg.trial(self.wire[0], seed, view, a) for a in range(5)]
                sg.paired(arms)
                if view == 0:
                    self.assertEqual(arms[0], collective.trial(self.legacy, seed, 100, 1))
                for a, rows in enumerate(arms):
                    self.assertEqual([r[:9]+[0, 0] for r in rows],
                                     sg.trial(self.wire[1], seed, view, a, False))
                changed += arms[2][32:] != arms[4][32:]
                for arm, t in ((1, 0), (4, 31)):
                    bad = deepcopy(arms)
                    bad[arm][t][0] ^= 1
                    with self.assertRaises(ValueError):
                        sg.paired(bad)
        self.assertGreater(changed, 0)

    def test_summary_and_rejection(self):
        self.assertAlmostEqual(life_test(dict(增=8, 减=2)), 0.109375)
        self.assertEqual(life_test(dict(增=0, 减=0)), "")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for tag, module, single in (("模仿", im, True), ("传信", sg, False)):
                folder = p/f"{tag}-1"
                module.run(folder, 99, 2)
                info, records = read(folder, single)
                self.assertEqual(info["配对轨迹"], 18 if single else 20)
                stats, diff = summarize(1, records, single)
                self.assertTrue(all(r["种子数"] == 2 for r in stats))
                self.assertTrue(all(r["增"]+r["平"]+r["减"] == 2 for r in diff))
                with self.assertRaisesRegex(ValueError, "种子重叠"):
                    analyze(p, [1, 1], single, p/"表")
                with (folder/"外部事件.jsonl").open("ab") as stream:
                    stream.write(b"!")
                with self.assertRaisesRegex(ValueError, "摘要不符"):
                    read(folder, single)


if __name__ == "__main__":
    unittest.main()
