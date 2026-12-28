"""事后定位。只复核已经改变请求或调用的配对，不估计新干预在全体的平均效果。"""
import argparse
from collections import Counter, defaultdict
from random import Random

from audit import require
import modules as m
from module_path import recover
import module_transfer as mt
from paired_results import DEST, behavior, joint, save, verified
import protocol as pr

RELATIONS = ("本代展示","经父代横传")
CASES = ("原对照","只留时点","时点和类别","同类内换序","独立期禁调","独立期清空")


def simplify(channel,mode,key):
    if mode==1:
        return bytes(int(bool(v)) for v in channel)
    if mode==2:
        return bytes(1+(v&16) if v else 0 for v in channel)
    if mode==3:
        # 不移动任何空位或类别标记。只置换同类别出现的编号。
        rng=Random(0x510000000000+key)
        data=list(channel)
        for flag in (0,16):
            index=[j for j,v in enumerate(channel) if v and (v&16)==flag]
            nums=[channel[j] for j in index]
            rng.shuffle(nums)
            for j,num in zip(index,nums):
                data[j]=num
        return bytes(data)
    return channel


def identity(rows):
    return (behavior(rows,24),[r[16:] for r in rows[24:48]])


def replay(img,seed,gen,i,trace,relation):
    left,full=trace[gen,i,3]
    cache={(m.FREE,full):left}
    cost=Counter(配对复跑=0,配对周期=0)
    def branch(k,lesson):
        if (k,lesson) not in cache:
            rows=pr.pair(m.trial,img,11,seed,gen,i,k,lesson)
            require(rows[:12]==left[:12],"接收前不一致")
            if k!=m.FREE:
                require(rows[:24]==branch(m.FREE,lesson)[:24],"关闭前不一致")
            cache[k,lesson]=rows
            cost.update(dict(配对复跑=1,配对周期=len(rows)))
        return cache[k,lesson]

    if relation:
        # 同一个子代只更换父代的展示来源。保留子代本人接收的同代材料。
        alt=mt.offer(trace[gen-1,i,6][0],24)
        control=m.Lesson(up=alt,across=full.across)
        if full==control:
            return {},cost
        right=branch(m.FREE,control)
    else:
        right,control=trace[gen,i,0]
        cache[m.FREE,control]=right
    a,b=identity(left),identity(right)
    if a==b:
        return {},cost
    result={}
    for k,label in enumerate(CASES):
        condition=(m.CLOSED if k==4 else m.RESET if k==5 else m.FREE)
        def alter(lesson):
            key=(seed*32+4*gen+i)*2
            return m.Lesson(up=simplify(lesson.up,k,key),across=simplify(lesson.across,k,key+1))
        x,y=alter(full),alter(control)
        new,other=branch(condition,x),branch(condition,y)
        c,d=identity(new),identity(other)
        def count(rows):
            return sum(m.audit(seed,gen,i,condition,rows)[-1][36:48])
        r=Counter(入选位置=1, 干预改变材料=int(x!=full or y!=control),
                  两侧材料不同=int(x!=y),换址有效差=count(new)-count(other),寿命差=len(new)-len(other))
        for idx,name in enumerate(("请求","调用")):
            original = a[idx]!=b[idx]
            r[name+"原有差异"]=int(original)
            r[name+"仍有差异"]=int(original and c[idx]!=d[idx])
            r[name+"两侧均原样"]=int(original and c[idx]==a[idx] and d[idx]==b[idx])
            r[name+"新差异"]=int(not original and c[idx]!=d[idx])
            r[name+"有改动机会"]=int(original and (x!=full or y!=control))
            r[name+"改动后均原样"]=int(original and (x!=full or y!=control)
                                      and c[idx]==a[idx] and d[idx]==b[idx])
        result[label]=r
    return result,cost


def run(series):
    seen,images,batches=set(),m.images(),[]
    for n in series:
        counts=defaultdict(Counter)
        costs=Counter()
        for j,(seed,entries) in enumerate(verified(mt.TAG,n,mt.SIZE,images,seen),1):
            trace=recover(seed,entries)
            for gen in range(1,8):
                for lane in range(4):
                    for relation in range(2 if gen>=2 else 1):
                        rows,time=replay(images,seed,gen,lane,trace,relation)
                        costs.update(time)
                        for name,c in rows.items():
                            counts[relation,name].update(c)
            if not j%64:
                print("复核群落",n,j,flush=True)
        batches.append((n,counts,costs))
    all_keys=[(r,k) for r in range(2) for k in CASES]
    whole={key:joint(c[key] for _,c,_ in batches) for key in all_keys}
    batches.append(("合并",whole,joint(v for _,_,v in batches)))
    headers=whole[0,CASES[0]].keys()
    stats=[dict(批次=n,来源=RELATIONS[r],条件=case,**{k:c[r,case][k] for k in headers})
           for n,c,_ in batches for r,case in all_keys]
    DEST.mkdir(parents=True,exist_ok=True)
    save(DEST/"展示变形复核.csv",stats)
    save(DEST/"展示复跑数.csv",[dict(批次=n,**v) for n,_,v in batches])
    print(batches[-1][-1])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("series",nargs="+",type=int)
    run(p.parse_args().series)
