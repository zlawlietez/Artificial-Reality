"""从已复核的公开记录导出离线调用图。只保留寿命、窗口命中数、获补时点和匿名调用。"""
import base64
import gzip
import json
from struct import pack

from audit import require
from isolate import ROOT
import modules as m
import module_transfer as mt
import routing as rt

DEST = ROOT/"runs"/"模块汇总"
LOCAL = "个体观测"
SOCIAL = "群落观测"
REVIEW = "复核观测"


def record(rows, valid):
    # 固定头三字节，随后每周期一字节标记、零至八个匿名编号。没有动作地址、写入值或输入。
    blob = bytearray((len(rows),sum(valid[24:36]),sum(valid[36:48])))
    for r in rows:
        n = sum(bool(v) for v in r[16:])
        blob.append(n+16*int(r[8]>0))
        blob.extend(r[16:16+n])
    return bytes(blob)


class Archive:
    def __init__(self, individual, review=False):
        self.single = individual
        self.blocks = []
        self.pending = {}
        self.name = REVIEW if review else LOCAL if individual else SOCIAL
        self.size = rt.SIZE if review else m.SIZE if individual else mt.SIZE

    def add(self, gen, lane, arm, rows, valid):
        key = (gen, lane, arm) if not self.single else (0,0,arm)
        require(key not in self.pending, "观察项重复")
        self.pending[key] = record(rows,valid)

    def complete(self):
        keys = list(sorted(self.pending))
        if self.single:
            expected = [(0,0,k) for k in range(self.size)]
        else:
            expected = [(g,i,k) for g in range(8) for i in range(4)
                        for k in (mt.MAIN if not g else range(len(mt.NAMES)))]
        require(keys==expected,"缺少匿名观察项")
        self.blocks.append(b"".join(self.pending[k] for k in keys))
        self.pending.clear()

    def save(self, folder):
        require(self.blocks and not self.pending, "观察项尚未核对完毕")
        header = pack("<II",len(self.blocks),self.size)
        data = header+b"".join(self.blocks)
        compressed = gzip.compress(data,compresslevel=6,mtime=0)
        require(gzip.decompress(compressed)==data,"观测档压缩错误")
        (folder/(self.name+".gz")).write_bytes(compressed)


def export(folder=DEST):
    template = (ROOT/"module_view.html").read_text(encoding="utf8")
    inputs = {"INDIVIDUAL": LOCAL, "GROUP": SOCIAL, "RECHECK": REVIEW}
    for key,name in inputs.items():
        data=(folder/(name+".gz")).read_bytes()
        template=template.replace("__"+key+"__",base64.b64encode(data).decode("ascii"))
    for key, names in (("LOCAL_NAMES",m.NAMES),("GROUP_NAMES",mt.NAMES),
                       ("REVIEW_NAMES",list(rt.NAMES.values()))):
        template=template.replace("__"+key+"__",json.dumps(names,ensure_ascii=False))
    output=folder/"匿名模块观察台.html"
    output.write_text(template,encoding="utf8")
    print(output.name, output.stat().st_size)


if __name__=="__main__":
    export()
