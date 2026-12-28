"""只用已知测试程序和来宾公开输出；不读取、模拟或保存任何实验体内部状态。"""
from copy import deepcopy
import unittest
from unittest.mock import patch

import exchange as ex
from isolate import build, isolated
import lineage as ln
import modules as m
import module_path as paths
import module_detail as detail
import module_relay as relay
import module_window as windows
import module_results as results
import module_transfer as mt
from paired_results import adjustments, paired
import protocol as pr
import reception as rc
import reception_results as rr
import routing
import routing_results as diagnosis
from module_view import Archive


class Channels(unittest.TestCase):
    def test_names_and_shuffle(self):
        seq = bytes([0,1,17,1,2,2,0,19,3,1,18,0])
        for seed in range(16):
            new = mt.rename(seq,seed)
            self.assertEqual(mt.rename(seq,seed),new)
            self.assertEqual([v&16 for v in new],[v&16 for v in seq])
            self.assertEqual([v==0 for v in new],[v==0 for v in seq])
            self.assertTrue(all(v!=x or v==0 for v,x in zip(new,seq)))
            for a, b in zip(new,seq):
                for c,d in zip(new,seq):
                    self.assertEqual((a&15)==(c&15),(b&15)==(d&15))
            self.assertEqual(sorted(mt.shuffle(seq,seed)),sorted(seq))
        self.assertEqual(mt.strip(seq),bytes([0,1,1,1,2,2,0,3,3,1,2,0]))

    def test_channel_contract(self):
        for bad in (b"",bytes([16])*12,bytes([9])*12,bytes(13),bytes([32])*12):
            with self.assertRaises(ValueError):
                m.Lesson(up=bad).tape(1)
        with self.assertRaises(ValueError):
            m.Lesson(up=bytes([17])*12).tape(0)
        with self.assertRaises(ValueError):
            m.Lesson(content=bytes([2,47,0,1])*12).tape(1)
        tape=m.Lesson(across=bytes([17])*12).tape(0)
        self.assertEqual(len(tape),72)
        self.assertEqual(len(tape+bytes([m.FREE])),73)
        rows = [[0]*24 for _ in range(48)]
        rows[0][12]=17
        self.assertEqual(mt.offer(rows,0)[0],17)
        for r in rows:
            r[13:]=[3]*11
        self.assertEqual(mt.offer(rows,0),bytes([17])+bytes(11))
        with self.assertRaises(ValueError):
            mt.offer(rows,12)
        rows[-1][9]=1
        with self.assertRaises(ValueError):
            mt.offer(rows,0)

    def test_contrasts(self):
        self.assertEqual(paired([0]*4)["双侧符号概率"],1)
        self.assertEqual(paired([0,1,1,1,1])["双侧符号概率"],.125)
        checks = [paired([1]*6),paired([1]*5),paired([1,0,-1])]
        adjustments(checks)
        self.assertEqual([c["族内校正"] for c in checks],[.09375,.125,1])

    def test_shifted_windows(self):
        rows=[[0]*24 for _ in range(48)]
        ok=[0]*48
        for t in (35,36,37,47):
            rows[t][3]=2
            rows[t][6]=3
            rows[t][8]=2
            ok[t]=1
        rows[46][3]=3
        rows[42][3]=1
        parts=[windows.outcomes(rows,ok,a,b) for _,a,b in windows.WINDOWS]
        self.assertEqual(parts[0]["获得补给"],2)
        self.assertEqual(parts[1]["合法写入"],3)
        self.assertEqual(parts[2]["有效改写"],3)
        self.assertEqual(parts[2],parts[0]+parts[1])
        ok[46]=1
        with self.assertRaises(ValueError):
            windows.outcomes(rows,ok,36,48)

    def test_ratios_use_whole_individuals(self):
        from collections import Counter
        def row(x,y):
            return Counter(改变数值=x,有效改写=y)
        data=[(row(4,1),row(2,2)),(row(0,0),row(2,0)),(row(6,3),row(1,0))]
        result=windows.ratios(data,0,1)
        self.assertEqual(result["有效占比差"],0)
        self.assertEqual(result["次数项"],2)
        self.assertGreater(result["占比差上界"],0)
        self.assertEqual(windows.ratios(data,0,0)["占比差上界"],0)
        self.assertEqual(windows.ratios(data[1:2],0,1)["有效占比差"],"")
        self.assertEqual(windows.ratios(data[0:1],0,1)["占比差下界"],"")

    def test_name_free_pattern(self):
        seq=bytes((1,17))+bytes(10)
        rows=[[0]*24 for _ in range(48)]
        rows[24][16:18]=[3,3]
        other=deepcopy(rows)
        other[24][16:18]=[3,5]
        for channel in (seq,mt.rename(seq,73)):
            report=results.structure(channel,rows,other)
            self.assertEqual((report["接收复现"],report["无示范复现"]),(1,0))
        self.assertEqual(results.structure(m.EMPTY,rows,other)["两帧机会"],0)

    def test_display_removal_preserves_timing(self):
        seq=bytes([0,1,17,1,2,2,0,19,3,1,18,0])
        self.assertEqual(relay.timing(m.Lesson(up=seq)).up,bytes(int(bool(v)) for v in seq))
        self.assertEqual(detail.simplify(seq,2,3),bytes((v&16)+int(bool(v)) for v in seq))
        for k in range(8):
            revised=detail.simplify(seq,3,k)
            self.assertEqual(sorted(revised),sorted(seq))
            self.assertEqual([(v&16,v==0) for v in seq],[(v&16,v==0) for v in revised])


class Guest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = m.images()
        cls.probe = m.images(True)

    def synthetic(self, k, kind=m.FREE, lesson=m.Lesson(), start=0):
        return pr.pair(m.trial,self.probe,11,start*4+k//4,1,k%4,kind,lesson,True)

    def test_nearest_and_voluntary_offer(self):
        rows = self.synthetic(0)
        self.assertEqual((rows[0][6],rows[0][12]),(98,17))
        self.assertEqual(self.synthetic(0,m.DIRECT)[0][6],33)
        self.assertEqual({self.synthetic(0,m.RANDOM,start=s)[0][6] for s in range(12)}, {33,98})
        self.assertEqual(self.synthetic(2)[0][6],33)
        self.assertEqual(self.synthetic(3)[0][6],0)
        self.assertEqual(self.synthetic(1)[0][6],33)
        self.assertFalse(any(r[12] for r in self.synthetic(1)))
        self.assertFalse(any(r[12] for r in rows[12:24]+rows[36:]))
        self.assertEqual(self.synthetic(0,m.CLOSED)[24][6],0)
        self.assertEqual(self.synthetic(0,m.RESET)[24][6],0)

    def test_merge_create_retire_chain(self):
        self.assertEqual(self.synthetic(5)[0][6],33)
        self.assertEqual(self.synthetic(5,m.NO_MERGE)[0][6],98)
        self.assertEqual(self.synthetic(13)[0][6],87)
        self.assertEqual(self.synthetic(6)[0][6],0)
        self.assertEqual(self.synthetic(7)[0][6],0)
        r = self.synthetic(4)[0]
        self.assertEqual((r[2],r[6]),(6,131))
        self.assertEqual(r[16:18],r[18:20])
        self.assertNotEqual(r[16],r[17])
        self.assertTrue(r[16] and r[17] and not any(r[20:]))

    def test_forced_timing(self):
        base=self.synthetic(8)
        for k,t in ((m.FIRST,12),(m.FIRST_RAND,12),(m.CHARGE,12),(m.LATE,36),
                    (m.LATE_RAND,36),(m.LATE_CHARGE,36)):
            rows=self.synthetic(8,k)
            self.assertEqual(rows[:t],base[:t])
            self.assertEqual(rows[t][2],2)
            if k in (m.CHARGE,m.LATE_CHARGE):
                self.assertEqual(rows[t][6],base[t][6])
                self.assertFalse(any(rows[t][16:]))
            else:
                self.assertIn(rows[t][6],(33,98))
                self.assertTrue(rows[t][16])
                self.assertEqual(rows[t][12],0)

    def test_independent_method_wires(self):
        lesson=m.Lesson(bytes([2,8,4,5])*12,bytes([17])*12,bytes([3])*12)
        for k,v in ((9,17),(10,3),(11,2)):
            rows=self.synthetic(k,lesson=lesson)
            self.assertEqual([rows[t][6] for t in (0,12,24,36)],[0,v,0,0])
            self.assertEqual(rows[12][13:16],[int(k==j) for j in (9,10,11)])
        same = m.Lesson(up=bytes([1,1])+bytes(10))
        changed = m.Lesson(up=bytes([1,2])+bytes(10))
        for src,v in ((same,1),(changed,0)):
            for seq in (src.up,mt.rename(src.up,15)):
                rows=self.synthetic(12,lesson=m.Lesson(up=seq))
                self.assertEqual(rows[24][6],v)
                self.assertEqual(rows[36][6],v)

    def test_fail_closed(self):
        for kw in (dict(modules=True,probe=True),dict(modules=True,exchange=True),
                   dict(reception=True,experience=True),dict(reception=True,lineage=True)):
            with self.assertRaises(ValueError):
                build(**kw)
        with patch("isolate._platform",side_effect=RuntimeError("没有分区")):
            with self.assertRaisesRegex(RuntimeError,"没有分区"):
                m.trial(self.img[0],0,0,0,m.FREE,m.Lesson())
        for mode,ticks in ((0,95),(10,96)):
            self.assertEqual(isolated(self.img[0],0,mode,ticks),bytes(65536))
        with self.assertRaises(ValueError):
            m.trial(self.probe[0],0,0,0,m.FREE,m.Lesson())
        for seed in (0,2**27-1):
            entries=m.sample(self.img,seed)
            self.assertEqual(len(entries),m.SIZE)
            scores,changes=results.local(seed,entries)
            self.assertEqual(len(changes),len(results.LOCAL))
            self.assertEqual(scores[m.FREE]["个体"],1)
            rows=entries[m.FREE][-1]
            for t,j,v in ((0,8,255),(0,9,255),(0,12,32),(24,14,1),(0,16,13),(0,2,9)):
                edited=deepcopy(rows)
                edited[t][j]=v
                with self.assertRaises(ValueError):
                    m.audit(seed,0,m.local_lane(seed),m.FREE,edited)
        with self.assertRaises(ValueError):
            m.trial(self.img[0],0,0,4,m.FREE,m.Lesson())

    def test_reception_pair(self):
        old=ex.images()
        new=rc.images()
        tape=bytes((2,1,4,8))*12
        for a in range(4):
            rows=pr.pair(rc.trial,new,2,42,3,1,a,tape)
            if a==3:
                self.assertEqual(rows,pr.pair(ex.trial,old,2,42,3,1,tape))
            if not a&2:
                self.assertFalse(any(r[13]==2 for r in rows))
            if not a:
                self.assertEqual(rows,pr.pair(rc.trial,new,2,42,3,1,0,ln.EMPTY))
        group=rc.sample(new,1101)
        summaries,_=rr.rebuild(1101,group)
        self.assertEqual(summaries[True,0,0]["个体"],28)
        self.assertEqual(len(group),212)
        group[0][0]=9
        with self.assertRaises(ValueError):
            rr.rebuild(1101,group)

    def test_social_paired_history(self):
        seed=10245
        group=mt.sample(self.img,seed)
        self.assertEqual(len(group),360)
        scores,changes,patterns=results.social(seed,group)
        self.assertTrue(all(scores[8,k]["个体"]==28 for k in range(12)))
        self.assertEqual((changes[3,6]["纵向输入变化"],changes[3,2]["横向输入变化"],
                          changes[5,11]["内容变化"]),(0,0,0))
        self.assertEqual(patterns[2]["有展示"],scores[8,2]["横向可见"])
        def reconstruction(blind):
            it,delivered=iter(group),[]
            def receive(g,i,k,lesson):
                *head,rows=next(it)
                self.assertEqual(head,[g,i,k])
                delivered.append(lesson)
                return [r[:13]+[0]*11 for r in rows] if blind else rows
            mt.walk(seed,receive)
            return delivered
        full=reconstruction(False)
        self.assertEqual(reconstruction(True),full)
        self.assertTrue(any(any(x.up) for x in full))
        self.assertTrue(any(any(x.across) for x in full))
        self.assertTrue(any(any(x.content) for x in full))
        traces=paths.recover(seed,group)
        response=paths.aliases(traces)
        self.assertEqual(response["请求改变"],changes[3,0]["独立请求变化"])
        rerun=relay.sample(self.img,seed)
        checked=relay.audit(seed,rerun)
        self.assertEqual(checked[0]["请求有别"],response["请求改变"])
        self.assertEqual(checked[0]["调用有别"],response["调用改变"])
        self.assertEqual(checked[0]["完整换址差"],
                         scores[8,3]["换址有效"]-scores[8,0]["换址有效"])
        for arm in (2,6):
            cut=paths.sever(self.img,seed,traces,arm)
            self.assertEqual(cut["子代位置"],24)
            self.assertEqual(cut["复跑对数"],cut["传给子代的展示变化"])
            check=checked[1 if arm==2 else 2]
            self.assertEqual(check["材料不同"],cut["传给子代的展示变化"])
            self.assertEqual(check["请求有别"],cut["子代请求变化"])
            self.assertEqual(check["完整寿命差"],cut["子代寿命差"])
        rerun[0][0]=10
        with self.assertRaises(ValueError):
            relay.audit(seed,rerun)
        with self.assertRaises(ValueError):
            paths.sever(self.img,seed,traces,4)
        group[-1][-1][0][0]=9
        with self.assertRaises(ValueError):
            results.social(seed,group)

    def test_route_controls_keep_original_conditions(self):
        img=routing.images()
        for seed in (5,57,500001,2**27-1):
            local=m.sample(self.img,seed)
            renewed=routing.sample(img,seed)
            self.assertEqual(len(renewed),routing.SIZE)
            archive=Archive(True,review=True)
            scores,_=diagnosis.check(seed,renewed,archive)
            self.assertEqual(len(archive.blocks),1)
            self.assertEqual(len(scores),routing.SIZE)
            for k,r in scores.items():
                early=sum(v for key,v in r.items() if key.endswith("获补"))
                self.assertEqual(early+48,r["存活"])
            for a,rows in renewed:
                if a<m.SIZE:
                    self.assertEqual(rows,local[a][1])
        with self.assertRaises(ValueError):
            routing.trial(self.img[0],1,m.FREE)
        with self.assertRaises(ValueError):
            routing.trial(img[0],1,m.FLAT)
