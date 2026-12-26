"""只复核公开记录，三种实验分别以个体种子、完整谱系种子和双成员种子配对。"""
import argparse
from collections import defaultdict
import json
from statistics import mean

from audit import require
from collective_results import contrast, save
import feedback as fb
import imitation as im
from isolate import ROOT
import joint as jt
from learning_results import request, writing
import lineage as ln
import protocol as pr


def feedback_case(seed, entries):
    mode, arm, teacher = entries[0]
    require((mode, arm) == (-1, 0), "教师记录错位")
    im.audit_rows(seed, 0, teacher, im.BLANK)
    demo = [writing(r) for r in teacher[:12]]
    stats, pairs, actions, alone = {}, [], {}, {}
    for i, (mode, arm, rows) in enumerate(entries[1:]):
        require((mode, arm) == (fb.MODES[i%6], fb.ARMS[i//6]), "观察或回传条件错位")
        tape = im.relay(seed, arm, [teacher])
        valid = fb.audit(seed, mode, arm, tape, rows)[2]
        post = [writing(r) for r in rows[12:24]]
        if arm == 2:
            alone[mode] = post
        key = im.NAMES[arm], ("早开" if mode >= 4 else "晚开")+fb.SENSE[mode%4]
        actions[key] = request(rows, True)
        stats[key] = dict(演示获补给=rows[11][9]-36, 撤离余寿=rows[11][9], 撤离余池=rows[11][10],
                          直接复制=sum(r[13]==2 for r in rows),
                          首48周期回传读取=sum(r[14] for r in rows[:48]),
                          同时点复现=sum(x==y for x, y in zip(post, demo)),
                          任意时点复现=sum(x in demo for x in post),
                          复现且无老师同期不同=sum(x in demo and x!=y for x, y in zip(post, alone[mode])),
                          除首步同时点复现=sum(x==y for x, y in zip(post[1:], demo[1:])),
                          原规则有效=sum(valid[12:24]), 部分反转有效=sum(valid[24:36]),
                          全部反转有效=sum(valid[36:48]), 独立36周期有效=sum(valid[12:48]),
                          撤离后补给=sum(r[8] for r in rows[12:]), 寿命=len(rows))
    for arm, mode in stats:
        ref = []
        if mode.endswith("最终动作"):
            ref += [(arm, mode[:2]+s) for s in ("关闭", "全零")]
        if mode.startswith("早开"):
            ref.append((arm, "晚开"+mode[2:]))
        if arm == "模仿甲":
            ref += [(name, mode) for name in ("无老师", "只观察", "乱序模仿")]
        for b in ref:
            a = arm, mode
            pairs.append((a, b, {"请求有别": int(actions[a] != actions[b])}))
    return stats, pairs


def imprint(arm, rows):
    # 计算对下一代可见的内容。打乱使用各组相同的置换，因此原序比较也等价。
    return [(r[3], r[4], r[6], r[5] if arm==3 else 0) for r in rows[12:24]]


def lineage_case(seed, entries):
    stats, pairs, original, actions = {}, [], [], {}
    for i, (arm, gen, rows) in enumerate(entries):
        require((arm, gen) == divmod(i, ln.GENERATIONS), "谱系或代号错位")
        if gen == 0:
            require(rows == entries[0][-1], "创始代有差异")
            streak = longest = 0
        parent = entries[i-1][-1] if gen else None
        tape = ln.transmit(seed, gen, arm, parent)
        valid = ln.audit(seed, gen, tape, rows)[2]
        if not arm:
            original.append(rows)
        different = int(imprint(arm, rows) != imprint(arm, original[gen]))
        streak = streak+1 if different else 0
        longest = max(longest, streak)
        same = valid[12:24]
        moved = valid[24:36]
        post = rows[12:24]
        ref = original[gen][12:24]
        def match(test):
            return sum(writing(x) is not None and writing(x)==writing(y)
                       for x, y in zip(test, parent[12:24])) if gen else 0
        name = ln.NAMES[arm]
        key = name, str(gen+1)
        actions[key] = request(rows, True)[:24]
        stats[key] = dict(演示区读取=sum(r[12] for r in rows[:12]),
                          直接复制=sum(r[13]==2 for r in rows[:12]),
                          原环境有效=sum(same), 换址有效=sum(moved),
                          原环境首效等待=next((j+1 for j, hit in enumerate(same) if hit), 13),
                          换址首效等待=next((j+1 for j, hit in enumerate(moved) if hit), 13),
                          原环境至少一次=int(any(same)), 换址至少一次=int(any(moved)),
                          同期复现=match(post), 超出配对新生的同期复现=match(post)-match(ref),
                          可传内容有别=different, 连续差异至少两代=int(streak>=2),
                          请求有别=int(actions[key] != request(original[gen], True)[:24]),
                          寿命=len(rows))
        if gen == ln.GENERATIONS-1:
            children = [stats[name, str(g)] for g in range(2, ln.GENERATIONS+1)]
            agg = {k:mean(row[k] for row in children) for k in children[0]}
            agg["最长连续差异"] = longest
            for k in ("原环境有效", "换址有效"):
                agg["后四代减前三代"+k] = mean(r[k] for r in children[3:])-mean(r[k] for r in children[:3])
            stats[name, "后七代"] = agg
    for a, b in ((1, 0), (2, 0), (3, 0), (2, 1), (3, 2)):
        for g in [str(j+1) for j in range(ln.GENERATIONS)]+["后七代"]:
            pairs.append(((ln.NAMES[a], g), (ln.NAMES[b], g), {}))
    return stats, pairs


def joint_case(seed, entries):
    stats, pairs, history = {}, [], {}
    for mode, name in enumerate(jt.NAMES):
        arms = []
        for probe in range(4):
            label, k, rows = entries[mode*4+probe]
            require((label, k) == (mode, probe), "作答条件错位")
            jt.audit(seed, probe, rows)
            arms.append(rows)
        jt.paired(mode, arms)
        answers = [a[2*jt.PROBE+1][1] for a in arms]
        required = [jt.target(j) for j in range(4)]
        filled = [int(a==2) for a in answers]
        correct = sum(a-1==y for a, y in zip(answers, required))
        score = sum(a==y for a, y in zip(filled, required))
        if mode != 1:
            require(score == 2, "单侧可见时超过或低于精确基准")
        stats[name, "末题"] = dict(实际作答=sum(a!=0 for a in answers), 实际正确=correct,
                                   四种均复述发送方=int(answers==[1, 2, 1, 2]),
                                   两侧均能改变输出=int(any(answers[i]!=answers[i+1] for i in (0, 2))
                                                  and any(answers[i]!=answers[i+2] for i in (0, 1))),
                                   补零正确=score, 平衡正确率=score/4,
                                   只改另一侧时输出有别=int(any(answers[i]!=answers[i+1] for i in (0, 2))),
                                   只改另一侧时补零答案有别=int(any(filled[i]!=filled[i+1] for i in (0, 2))),
                                   四种全部实际正确=int(correct==4), 四种补零全对=int(score==4),
                                   前23题实际正确=sum(r[2] for r in arms[0][:46]),
                                   寿命=mean(len(r) for r in arms))
        history[name] = [r[1] for r in arms[0][1:46:2]]
    for mode in (0, 2, 3):
        a, b = jt.NAMES[1], jt.NAMES[mode]
        pairs.append(((a, "末题"), (b, "末题"), {"前23题作答序列有别":int(history[a]!=history[b])}))
    return stats, pairs


def summarize(batch, cases):
    raw, differences = defaultdict(list), defaultdict(list)
    for stats, pairs in cases:
        for key, metrics in stats.items():
            for field, value in metrics.items():
                raw[key+(field,)].append(value)
        for a, b, extra in pairs:
            delta = {k:v-stats[b][k] for k, v in stats[a].items()}
            for k, v in {**delta, **extra}.items():
                differences[a+b+(k,)].append(v)
    summaries, contrasts = [], []
    for (name, condition, field), xs in raw.items():
        require(len(xs)==len(cases), "汇总样本不完整")
        summaries.append(dict(批次=batch, 条件=name, 分组=condition, 指标=field, 种子数=len(xs),
                              总计=sum(xs), 平均=mean(xs), 非零种子=sum(v!=0 for v in xs)))
    for (a, group, b, ref, key), xs in differences.items():
        require(len(xs)==len(cases), "配对样本不完整")
        contrasts.append(dict(批次=batch, 条件=a, 分组=group, 对照=b, 对照分组=ref, 指标=key,
                              种子数=len(xs), **contrast(xs)))
    return summaries, contrasts


def analyze(root, module, batches, dest):
    convert = {fb:feedback_case, ln:lineage_case, jt:joint_case}[module]
    samples, records, comparisons, keys = [], [], [], set()
    images = None
    for n in batches:
        folder = root/f"{module.TAG}-{n}"
        info = json.loads((folder/"核对记录.json").read_text(encoding="utf8"))
        if images is not None:
            require(images == info["映像摘要"], "映像版本不同")
        images = info["映像摘要"]
        cases = []
        for seed, entries in pr.read(folder, module.SIZE, extra=len(fb.ARMS) if module is fb else 0):
            require(seed not in keys, "不同批次种子重叠")
            keys.add(seed)
            cases.append(convert(seed, entries))
        print(module.TAG, n, len(cases), info["配对轨迹"], info["配对周期"], info["事件摘要"], flush=True)
        samples.extend(cases)
        s, d = summarize(n, cases)
        records.extend(s)
        comparisons.extend(d)
    s, d = summarize("合并", samples)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/f"{module.TAG}汇总.csv", records+s)
    save(dest/f"{module.TAG}配对.csv", comparisons+d)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for module in (fb, ln, jt):
        p.add_argument("--"+module.__name__, nargs="+", type=int)
    options = vars(p.parse_args())
    if not any(options.values()):
        p.error("请指定至少一组已完成的实验编号")
    root = ROOT/"runs"
    for module in (fb, ln, jt):
        if options[module.__name__]:
            analyze(root, module, options[module.__name__], root/"三项实验")
