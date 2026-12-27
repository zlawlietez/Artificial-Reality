"""根据复核后的代际汇总、同父分支和消融配对作图。"""
import csv
from math import ceil
from pathlib import Path

from exchange_results import DEST


def render(folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle

    def read(name):
        with (folder/(name+".csv")).open(encoding="utf-8-sig") as f:
            return [r for r in csv.DictReader(f) if r["批次"]=="合并" and r["环境"]=="全部"]

    sums = {(r["条件"], r["世代"]):r for r in read("分代汇总")}
    pairs = {(r["条件"], r["对照"], r["世代"], r["指标"]):r for r in read("群落配对")}
    cut = {r["指标"]:r for r in read("消融配对") if r["世代"]=="后七代"}
    main = sums["混合纵向","后七代"]
    later = next(r for r in read("未获奖片段消融") if r["世代"]=="后七代")
    passed, retried, earned, copied = [int(main[k]) for k in
                                     ("未获奖片段", "未奖后重做", "未奖后得奖", "未奖后仅复制得奖")]
    face = Path("C:/Windows/Fonts/msyh.ttc")
    bold = face.with_name("msyhbd.ttc")
    def font(strong):
        if face.exists():
            return font_manager.FontProperties(fname=bold if strong and bold.exists() else face)
        return font_manager.FontProperties(family=["Noto Sans CJK SC", "Source Han Sans SC"],
                                           weight="bold" if strong else "normal")
    ink, muted, pale, line = "#102D40", "#516775", "#F0F6F7", "#DDE7EB"
    teal, blue, rust = "#007664", "#2A5EA2", "#AB4828"
    fig = plt.figure(figsize=(11.5, 8.1), dpi=150, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1150), ylim=(810, 0))
    ax.set_axis_off()

    def label(x, y, s, size=12, color=ink, strong=False, ha="left"):
        ax.text(x, y, s, va="center", ha=ha, fontproperties=font(strong),
                fontsize=size, color=color)

    def rect(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    label(42, 43, "没得奖的行为，后来有用吗？", 22, ink, True)
    label(1106, 46, f"{main['群落数']} 个群落   /   每群落 4 条谱系   /   8 代", 12, muted, ha="right")
    label(44, 87, "纵向传递时优先保留获奖片段，其余各有一半机会参与补位。统计第 2 至 8 代，按接收次数计。", 12.5, muted)
    rect(42, 115, 1066, 108, pale)
    for i, (v, desc, col) in enumerate(((passed, "收到的未获奖片段", ink),
                                         (retried, "演示时重做过其中的写入", blue),
                                         (earned, "重做时获得补给", teal))):
        x = 69+i*345
        if i:
            rect(x-25, 131, 1.5, 75, line)
        label(x, 152, f"{v:,}", 21, col, True)
        label(x, 197, desc, 12.5, muted)
    label(44, 257, f"其中 {later['跨至少两代首次获奖']} 个片段传递至少两次才首次获奖。上述 {copied:,} 个片段在演示中获奖的动作均由程序直接复制。", 12, rust)
    label(42, 316, "示范结束后，独立行动有改善吗？", 17, ink, True)
    label(1106, 317, "原环境与换址后分别观察 12 个周期", 11.5, muted, ha="right")
    cases = [("纵向", "保留未获奖片段", None), ("纵向", "混合筛选与只留获奖相比", "只留获奖"),
             ("横向", "只交换示范排法", "仅换方式"), ("横向", "只交换行为内容", "仅换内容"),
             ("横向", "同时交换排法和内容", "同时交换")]

    def extract(key, metric):
        if key is None:
            return cut[metric]
        if key=="只留获奖":
            return pairs["混合纵向", key, "后七代", metric]
        return pairs[key, "混合纵向", "同父末代", metric]

    label(45, 370, "干预条件", 12.5, muted, True)
    for j, (kind, title, _) in enumerate(cases):
        y = 418+51*j+(14 if j>=2 else 0)
        label(45, y, kind, 11.5, teal if j<2 else blue, True)
        label(102, y, title, 12.5)
    rect(43, 501, 1064, 1, line)
    bound = max(.01, ceil(max(abs(float(extract(key, metric)[f])) for _, _, key in cases
                              for metric in ("独立有效", "换址有效") for f in ("下界", "上界"))*100)/100)
    for start, metric, heading in ((367, "独立有效", "原环境有效改写"), (756, "换址有效", "换址后有效改写")):
        mid = start+122
        label(mid, 370, heading, 13, ink, True, "center")
        for t in (-bound, 0, bound):
            x = mid+122*t/bound
            rect(x, 394, 1.4, 268, line if t else "#8296A4")
            label(x, 684, f"{t:g}", 11, muted, ha="center")
        for j, (_, _, key) in enumerate(cases):
            y = 418+51*j+(14 if j>=2 else 0)
            row = extract(key, metric)
            color = teal if j<2 else blue
            a, b, avg = [mid+122*float(row[k])/bound for k in ("下界", "上界","均差")]
            ax.plot([a,b], [y,y], color=color, lw=2.3, solid_capstyle="round")
            ax.scatter([avg], [y], s=80, facecolors=color, edgecolors="white", linewidth=.85, zorder=4)
            label(start+266, y, f"{float(row['均差']):+.4f}", 11.5, color, True)
    rect(42, 715, 1066, 1.5, line)
    label(42, 743, "圆点为每名后代有效改写的平均增减次数，横线为按群落配对的近似 95% 区间。正值表示增加。", 11.5, muted)
    label(42, 778, "首行为保留减去原位遮蔽的结果。横向三行均在相同父代下与不交换的末代配对。", 11.5, muted)
    fig.savefig(folder/"双向传递.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    render(DEST)
