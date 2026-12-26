"""只读分开实验的汇总表，生成中文结果图。"""
import csv
from pathlib import Path

from isolate import ROOT


def render(folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle

    def read(table):
        with (folder/(table+".csv")).open(encoding="utf-8-sig") as f:
            return [r for r in csv.DictReader(f) if r["批次"] == "合并"]

    student = {r["指标"]: r for r in read("模仿汇总") if r["条件"] == "模仿甲"}
    group = {(r["视野"], r["对照"]): r for r in read("传信配对")
             if r["实验"] == "固定邻居" and r["指标"] == "寿命"}
    n = int(student["直接复制"]["种子数"])
    m = int(group["完整视野", "断开"]["种子数"])
    if min(n, m) < 2:
        raise ValueError("至少需要两个种子才能绘制区间")
    face = Path("C:/Windows/Fonts/msyh.ttc")
    bold = face.with_name("msyhbd.ttc")

    def font(strong):
        if face.exists():
            return font_manager.FontProperties(fname=bold if strong and bold.exists() else face)
        return font_manager.FontProperties(family=["Noto Sans CJK SC", "Source Han Sans SC"],
                                            weight="bold" if strong else "normal")

    ink, muted, line = "#112F43", "#475F71", "#DCE6EA"
    teal, blue, ochre = "#007769", "#235FAD", "#A1481B"
    fig = plt.figure(figsize=(11.2, 7.45), dpi=155, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1120), ylim=(745, 0))
    ax.set_axis_off()

    def label(x, y, s, size=12, color=ink, strong=False, ha="left"):
        ax.text(x, y, s, va="center", ha=ha, fontproperties=font(strong),
                fontsize=size, color=color)

    def rect(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    label(40, 42, "老师离开后，学生还能复现动作吗？", 20, ink, True)
    label(1080, 44, f"单体实验   /   {n:,} 个配对种子", 12, muted, ha="right")
    label(40, 86, "顺序模仿组每段观察 12 个周期。位置和写入值都相同，才计作一次匹配。", 13, muted)
    rect(40, 116, 1040, 136, "#F2F7F8")
    rect(392, 136, 1.5, 96, line)
    rect(723, 136, 1.5, 96, line)

    def count(key):
        return int(student[key]["总计"])

    auto, total = count("直接复制"), 12*n
    cells = [
        (62, "演示期间，程序直接复制", auto, f"占演示周期的 {auto/total:.1%}", teal),
        (416, "撤离后，按原时点匹配", count("撤离同相复现"), "同一时点核对老师的原动作", blue),
        (747, "撤离后，允许时点不同", count("撤离任意相位复现"),
         f"其中 {count('其中与无老师同周期同动作'):,} 次在无老师组也出现", ochre)]
    for x, title, number, note, color in cells:
        label(x, 143, title, 13, ink, True)
        label(x, 185, f"{number:,} / {total:,}", 20, color, True)
        label(x, 226, note, 11.5, muted)

    label(40, 307, "固定邻居传信，群体能多活多久？", 20, ink, True)
    label(1080, 309, f"百成员实验   /   {m:,} 个配对种子", 12, muted, ha="right")
    label(40, 350, "横轴为固定邻居组减去各对照组的平均寿命，单位为周期。正值表示固定邻居组活得更久。", 12.5, muted)
    bound = max(2, int(max(abs(float(r[k])) for r in group.values() for k in ("下界", "上界")))+1)
    for idx, (view, color) in enumerate((("完整视野", teal), ("局部视野", blue))):
        start = 224 + 438*idx
        mid, end = start+154, start+308
        label(mid, 401, view, 14, color, True, "center")
        for tick in (-bound, -bound/2, 0, bound/2, bound):
            x = mid+154*tick/bound
            rect(x, 429, 1 if tick else 2, 185, line if tick else "#758997")
            label(x, 633, f"{tick:g}", 11, muted, ha="center")
        for j, control in enumerate(("断开", "自身回传", "轮换邻居", "中途切断")):
            y = 449+48*j
            r = group[view, control]
            if idx == 0:
                label(40, y, "对比"+control, 13)
            a, b, v = [mid+154*float(r[k])/bound for k in ("下界", "上界", "均差")]
            ax.plot([a, b], [y, y], color=color, lw=2.3, solid_capstyle="round")
            ax.scatter([v], [y], s=78, color=color, edgecolors="white", linewidth=.85, zorder=4)
            label(end+28, y, f"{float(r['均差']):+.2f}", 12.5, color, True)
    rect(40, 668, 1040, 1.5, line)
    label(40, 702, "圆点表示配对均差，横线表示近似 95% 区间。以种子为样本，各比较未作多重校正。", 12, muted)
    fig.savefig(folder/"模仿与传信.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    render(ROOT/"runs"/"分开实验")
