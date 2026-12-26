"""选择两批已完成的配对，生成百成员结果图。绘图依赖仅用于历史报告。"""
import argparse
from pathlib import Path

from collective_results import contrast, read, ROOT


def measure(series):
    info, records, swaps = read(ROOT/"runs"/f"群体-{series}")
    yes = [s for s in swaps if s["成员数"] == 100 and s["同获准时表决写零"] != ""]
    counts = [sum(s[k] for s in yes) for k in ("同获准时表决写零", "同获准时探索写零")]
    diff = [a["寿命"]-b["寿命"] for a,b in zip(records[100,2], records[100,1])]
    return info["种子数"], len(yes), counts, contrast(diff)


def render(series, repeat):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    face = Path("C:/Windows/Fonts/msyh.ttc")
    bold = face.with_name("msyhbd.ttc")
    def font(weight):
        if face.exists():
            return font_manager.FontProperties(fname=bold if weight and bold.exists() else face)
        return font_manager.FontProperties(family=["Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei"],
                                           weight="bold" if weight else "normal")

    samples = [measure(series), measure(repeat)]
    ink, muted, track = "#122F42", "#486275", "#EAF0F4"
    navy, teal, orange = "#335E91", "#087967", "#AF4A29"
    fig = plt.figure(figsize=(11.4, 7.3), dpi=150, facecolor="white")
    ax = fig.add_axes([0,0,1,1], xlim=(0,1140), ylim=(730,0))
    ax.set_axis_off()

    def label(x, y, s, size=12, color=ink, strong=False, ha="left"):
        ax.text(x, y, s, ha=ha, va="center", fontproperties=font(strong),
                fontsize=size, color=color)
    def rect(x, y, w, h, c):
        ax.add_patch(Rectangle((x,y), w, h, facecolor=c, edgecolor="none"))

    label(42, 43, "百成员群体中，改选少数意见带来什么变化？", 22, strong=True)
    label(42, 87, "每个成员一票。出现低票候选时，探索组有 15% 的概率改选其中一项。", 13, muted)
    rect(42, 117, 1056, 1.5, track)
    label(42, 152, "首次改选时，写入值为零的比例", 16, strong=True)
    label(42, 185, "只比较此前经历相同、当次两边都获准写入的配对。", 12, muted)
    for i,(sid,(n,den,counts,d)) in enumerate(zip((series, repeat),samples)):
        y = 226+i*87
        label(42, y+9, f"第 {sid} 批", 12, strong=True)
        label(42, y+34, f"{den:,} 对获准", 11, muted)
        for j, (count,color,name) in enumerate(zip(counts,(navy,teal),("最高票","少数意见"))):
            cy = y+31*j
            label(242, cy, name, 12, color, True,"right")
            rect(258,cy-10, 595,20, track)
            if den:
                rect(258,cy-10,595*count/den,20,color)
                label(873,cy,f"{count/den:.1%}",13,color,True)
                label(1096,cy,f"{count} / {den}",12,muted,ha="right")
            else:
                label(873,cy,"无可比样本",12,muted)
        y = 507+i*85
        label(42,y, f"第 {sid} 批",12,strong=True)
        label(42,y+26,f"{n:,} 对种子",11,muted)
        left = 177
        for key,c in (("减",orange),("平","#DFE8EF"),("增",teal)):
            w = 920*d[key]/n
            if w > 0:
                rect(left,y-15,w,43,c)
                if w>56:
                    label(left+w/2,y+6,str(d[key]),13,ink if key=="平" else "white",True,"center")
            left += w
        diff = f"平均差 {d['均差']:+.3f} 周期".replace("-","−")
        if d["下界"] != "":
            diff += f"     约 95% 区间  {d['下界']:+.3f} 至 {d['上界']:+.3f}".replace("-","−")
        label(177,y+49,diff,11.5,muted)
    rect(42,388,1056,1.5,track)
    label(42,427,"加入探索后，群体寿命的变化",16,strong=True)
    label(42,461,"与同种子的等权表决组比较，计入全批种子。",12,muted)
    for x,c,name in ((720,orange,"缩短"),(846,"#DFE8EF","不变"),(973,teal,"延长")):
        rect(x,418,15,15,c)
        label(x+23,426,name,12)
    rect(42,672,1056,1.5,track)
    label(42,700,"每个群体共用一条寿命。上图统计首次改选的子集，下图统计全程结果。",11,muted)
    dest=ROOT/"runs"/f"群体-{series}"/f"百成员对照-{repeat}.png"
    fig.savefig(dest)
    plt.close(fig)
    return dest


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=int)
    parser.add_argument("repeat", type=int)
    args=parser.parse_args()
    print(render(args.series,args.repeat))
