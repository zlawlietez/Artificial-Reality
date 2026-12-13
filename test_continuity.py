"""分区接续与单向公开记录的回归测试。个体指令只在硬件分区内运行。"""
from contextlib import closing
from copy import deepcopy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from audit import FIELDS
from capsule import advance
from evaluate import collect
from isolate import build
from observe import chunk, dashboard, server
from public import encode, records
from run import experiment
from study import Study, compare, initial, track, verify


class Continuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = build()
        cls.image = build(continuity=True, observe=True)

    def advance(self, start, packet, end, seed=7, rule=0):
        return advance(self.image, seed, 11, end, [seed, 2], start, packet,
                       (start, 0, rule, 0, {}, True), start[0] == 0)

    def test_split_matches_uninterrupted_legacy(self):
        for seed in (0, 7, 17, 2**32-1):
            full = experiment(self.legacy, seed, 11, 256)
            ledger, packet, rows = initial(seed, 2), None, []
            for end in (1, 7, 16, 32, 47, 49, 256):
                if not any(ledger[1]):
                    break
                ledger, segment, packet = self.advance(ledger, packet, end, seed)
                rows.extend(dict(zip(FIELDS, row[:12])) for row in segment)
            self.assertEqual(full["事件"], rows)
            self.assertEqual(full["终态"], ledger[5])
            self.assertEqual(full["剩余计算量"], ledger[3])
            self.assertIsNone(packet)

    def test_invalid_packet_never_becomes_birth(self):
        state, _, packet = self.advance(initial(7, 2), None, 16)
        for bad in (packet[:9], packet[:-1]+bytes([packet[-1] ^ 1]), None):
            with self.assertRaises((OSError, ValueError)):
                self.advance(state, bad, 17)
        with self.assertRaises((OSError, ValueError)):
            self.advance(state, packet, 17, seed=8)
        changed = deepcopy(state)
        changed[1][0] += 1
        with self.assertRaises((OSError, ValueError)):
            self.advance(changed, packet, 17)

    def test_no_revival(self):
        final, rows, packet = self.advance(initial(7, 2), None, 256)
        self.assertFalse(any(final[1]))
        self.assertIsNone(packet)
        with self.assertRaisesRegex(ValueError, "终止"):
            self.advance(final, packet, 256)
        dead = set()
        for r in rows:
            self.assertNotIn(r[1], dead)
            if r[8]:
                self.assertNotIn(r[7], dead)
            if not r[9]:
                dead.add(r[1])
        self.assertEqual(len(dead), 3)

    def test_high_bits_rule_and_reversal(self):
        for rule in (1, 2):
            _, rows, _ = self.advance(initial(7, 2), None, 48, rule=rule)
            self.assertTrue(any(r[8] for r in rows))
            self.assertTrue(any(sum(r[12:16]) for r in rows))

    def test_pause_fork_resume_and_compare(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            args = root, 7, 0, 2, 16
            for observed in (True, False):
                with closing(Study(*args, observed)) as study:
                    study.run(16)
                    self.assertEqual(study.state((0, 0, 0))[0], study.state((0, 0, 1))[0])
                    if observed:
                        prefix = study.log.read_bytes()
                        study.log.write_bytes(b"invalid")
                    else:
                        self.assertEqual(prefix, study.log.read_bytes()[:len(prefix)])
                with closing(Study(*args, observed)) as study:
                    study.run()
                    self.assertTrue(study.log.read_bytes().startswith(prefix))
                    self.assertEqual(study.db.execute("SELECT count(*) FROM paused").fetchone()[0], 12)
                    self.assertEqual(study.db.execute(
                        "SELECT count(*) FROM active WHERE packet IS NOT NULL").fetchone()[0], 0)
                    self.assertFalse(study.step((0, 0, 0), 256, {}))
                    self.assertEqual(len(collect(study.log)[1]), 42)
            with closing(Study(*args, False)) as off, closing(Study(*args, True)) as on:
                self.assertEqual(verify(off, on)["轨迹对"], 42)
                a, b = [list(track(x.db, (0, 0, 0))) for x in (off, on)]
                b[0][10][0][2] ^= 1
                with self.assertRaisesRegex(ValueError, "观测改变事件"):
                    compare(a, b)
            with self.assertRaisesRegex(ValueError, "拒绝混用"):
                Study(root, 7, 0, 3, 16, True)


class Observer(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "外部事件.jsonl"
        before, after = initial(0, 0), initial(0, 0)
        after[0], after[1][0], after[3] = 1, 47, 760
        row = [0, 0, 8, 0, 0, 0, 0, 0, 0, 47, 48, 0] + [0]*8
        self.part = [2, 1, 0, 0, 0, 0, 0, 1, 1, before, [row], after]
        self.path.write_bytes(encode(self.part))

    def test_whitelist_and_partial_line(self):
        raw = self.path.read_bytes()
        self.path.write_bytes(raw + raw[:13])
        self.assertEqual(list(records(self.path)), [(len(raw), self.part)])
        for extra in (self.part+["private"], self.part[:10]+[[[0]*21], self.part[11]]):
            with self.assertRaises(ValueError):
                encode(extra)
        self.part[10][0][6] = 1
        with self.assertRaises(ValueError):
            encode(self.part)

    def test_export_disallows_connections(self):
        html = dashboard(chunk(self.path)).decode("utf-8")
        self.assertIn("connect-src 'none'", html)
        self.assertNotIn("__ARCHIVE__", html)
        self.assertNotIn("__VIEWER__", html)
        self.assertNotIn("vault", html)

    def test_only_read_fixed_routes_and_live_tail(self):
        with server(self.path, 0) as httpd:
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                def get(method, url, headers=None):
                    with closing(http.client.HTTPConnection(
                            "127.0.0.1", httpd.server_port, timeout=4)) as c:
                        c.request(method, url, headers=headers or {})
                        r = c.getresponse()
                        return r.status, r.read()
                raw = self.path.read_bytes()
                self.assertEqual(get("GET", "/")[0], 200)
                self.assertEqual(get("GET", "/vault/7-1.sqlite")[0], 404)
                self.assertEqual(get("GET", "/events?from=-1")[0], 404)
                self.assertEqual(get("GET", "/", {"Host": "example.invalid"})[0], 403)
                for method in ("POST", "DELETE", "PUT", "PATCH"):
                    self.assertEqual(get(method, "/events?from=0")[0], 501)
                self.assertEqual(self.path.read_bytes(), raw)
                cursor, data = json.loads(get("GET", "/events?from=0")[1])
                self.assertEqual(data, [self.part])
                self.assertEqual(json.loads(get("GET", f"/events?from={cursor}")[1])[1], [])
                with self.path.open("ab") as f:
                    f.write(raw)
                self.assertEqual(json.loads(get("GET", f"/events?from={cursor}")[1])[1], data)
            finally:
                httpd.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
