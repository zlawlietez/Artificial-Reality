"""读取三项汇总表和断链核验表，生成研究图。"""
import csv
from pathlib import Path

from isolate import ROOT


def render(folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle

    def table(name):
        with (folder/(name+".csv")).open(encoding="utf-8-sig") as f:
            return [r for r in csv.DictReader(f) if r["批次"] == "合并"]

    def data(name):
        return {(r["条件"], r["分组"], r["指标"]): r for r in table(name+"汇总")}

    fam, own, pair = map(data, ("谱系", "动作感知", "信息整合"))
    detail = "动作及后果"
    c = next(r for r in table("谱系断链") if r["条件"]==detail and r["跨越传递次数"]=="2")
    n = int(fam[detail, "1", "换址有效"]["种子数"])
    ns = int(own["模仿甲", "晚开最终动作", "寿命"]["种子数"])
    nq = int(pair["真实传信", "末题", "补零正确"]["种子数"])
    face = Path("C:/Windows/Fonts/msyh.ttc")
    bold = face.with_name("msyhbd.ttc")

    def font(strong):
        if face.exists():
            return font_manager.FontProperties(fname=bold if strong and bold.exists() else face)
        return font_manager.FontProperties(family=["Noto Sans CJK SC", "Source Han Sans SC"],
                                            weight="bold" if strong else "normal")

    ink, muted, pale, line = "#102E41", "#4B6373", "#EFF6F6", "#DCE6E8"
    teal, blue, rust = "#007966", "#285F9F", "#AD4724"
    fig = plt.figure(figsize=(11.8, 8.75), dpi=150, facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1180), ylim=(875, 0))
    ax.set_axis_off()

    def label(x, y, s, size=12, color=ink, strong=False, ha="left"):
        ax.text(x, y, s, va="center", ha=ha, fontproperties=font(strong),
                fontsize=size, color=color)

    def rect(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    label(42, 43, "祖辈的经验能传到孙代吗？", 22, ink, True)
    label(1138, 46, f"八代追踪   /   {n:,} 个配对种子", 12.5, muted, ha="right")
    label(44, 90, "在同时展示动作和改写结果的谱系中，单独撤掉父代收到的示范，观察孙代怎样变化。", 13, muted)
    rect(42, 120, 1096, 113, pale)
    for i, (k, desc, color) in enumerate((("可检验", "可比较的祖孙位置", ink),
                                          ("输入改变", "孙代看到的示范改变", blue),
                                          ("撤离后请求改变", "示范结束后孙代的请求改变", teal))):
        x = 70+355*i
        if i:
            rect(x-25, 141, 1.5, 72, line)
        label(x, 159, f"{int(c[k]):,}", 21, color, True)
        label(x, 204, desc, 12.5, muted)

    label(42, 278, "换到新地址后，每代比完全新生组多了几次有效改写？", 16.5, ink, True)
    label(1138, 280, "每代合计   /   次", 11.5, muted, ha="right")
    def moved(name, g):
        return int(fam[name, str(g), "换址有效"]["总计"])
    delta = [moved(detail, g)-moved("完全新生", g) for g in range(2, 9)]
    unit = 77/max(1, max(abs(v) for v in delta))
    rect(49, 405, 1077, 1.7, "#93A7AE")
    for g, value in enumerate(delta, 2):
        x = 130+153*(g-2)
        col = teal if value>0 else rust if value<0 else muted
        rect(x-33, min(405, 405-value*unit), 66, abs(value)*unit, col)
        label(x, 405-value*unit+(-17 if value>=0 else 17), f"{value:+d}" if value else "0",
              12.5, col, True, "center")
        label(x, 529, f"第 {g} 代", 11.5, muted, ha="center")
    own_sum, ref_sum = [sum(moved(a,g) for g in range(2,9)) for a in (detail, "完全新生")]
    label(42, 571, f"七代合计，动作及后果组有效改写 {own_sum:,} 次，完全新生组 {ref_sum:,} 次。"
                     "换址后，照抄原地址无法获得补给。", 12.5, muted)
    rect(42, 605, 1096, 1.7, line)
    rect(597, 631, 1.5, 205, line)
    label(42, 646, "自身动作感知", 16, ink, True)
    label(552, 646, f"{ns:,} 个种子", 11.5, muted, ha="right")
    label(42, 687, "顺序模仿并回传动作，比较补给开放时点", 12, muted)
    for i, name in enumerate(("晚开最终动作", "早开最终动作")):
        y = 733+49*i
        span, hits = [float(own["模仿甲", name, k]["平均"]) for k in ("寿命", "独立36周期有效")]
        label(43, y, ("撤离时", "演示时")[i], 12)
        rect(133, y-8, span*2.65, 16, (blue, teal)[i])
        label(353, y, f"{span:.2f} 周期", 11.5, ink, True)
        label(486, y, f"{hits:.2f} 次", 11.5, ink, True)
    label(42, 826, "横条为平均寿命，右列为撤离后 36 周期平均有效次数。", 11, muted)
    label(636, 646, "双成员信息整合", 16, ink, True)
    label(1138, 646, f"{nq:,} 个种子", 11.5, muted, ha="right")
    get = lambda k: int(pair["真实传信", "末题", k]["总计"])
    ok, total = get("实际正确"), get("实际作答")
    values = (ok, total-ok, nq*4-total)
    label(636, 687, f"真实传信，共 {nq*4:,} 次平衡测试", 12, muted)
    x = 637
    for i, (v, col, title) in enumerate(zip(values, (teal, rust, "#C3D0D9"), ("正确", "错误", "沉默"))):
        w = 500*v/(4*nq)
        rect(x, 719, w, 24, col)
        x += w
        label(636+168*i, 779, f"{title}  {v:,}", 12, col if i<2 else muted, True)
    label(636, 826, f"沉默按固定的零补齐后，正确率为 {get('补零正确')/(4*nq):.2%}。", 11, muted)
    fig.savefig(folder/"三项隔离实验.png", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    render(ROOT/"runs"/"三项实验")
