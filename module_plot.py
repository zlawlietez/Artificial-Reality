"""从已核对的配对表作图。所有有效改写差异均来自同一时长的独立窗口。"""
import csv
from math import ceil
from pathlib import Path
from paired_results import DEST


def combined(name, folder, **filters):
    with (folder/(name+".csv")).open(encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r["批次"]=="合并" and
                all(r[k]==v for k,v in filters.items())]


def canvas(height):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle
    fig = plt.figure(figsize=(12,height/100), dpi=150, facecolor="white")
    ax = fig.add_axes([0,0,1,1],xlim=(0,1200),ylim=(height,0))
    ax.set_axis_off()
    fonts=[]
    for bold in (False,True):
        f=Path("C:/Windows/Fonts")/("msyhbd.ttc" if bold else "msyh.ttc")
        fonts.append(font_manager.FontProperties(fname=f) if f.exists() else
                     font_manager.FontProperties(family=["Noto Sans CJK SC","Source Han Sans SC"],
                                                 weight="bold" if bold else "normal"))
    def label(x,y,s,size=12,color="#102E38",strong=False,ha="left"):
        ax.text(x,y,s,fontsize=size,fontproperties=fonts[int(strong)],color=color,
                ha=ha,va="center")
    def rect(x,y,w,h,c):
        ax.add_patch(Rectangle((x,y),w,h,facecolor=c,edgecolor="none"))
    def save(name):
        fig.savefig(name,facecolor="white")
        plt.close(fig)
    return ax,label,rect,save


TEAL, BLUE, SUB, LINE, LIGHT, INK = "#007563","#3B56A4","#4B6671","#D6E3E4","#F0F6F5","#102E38"


def main_plot(folder):
    ax,text,rect,save=canvas(991)
    cases = [
        ("个体","自主匹配","自主时随机","自主匹配","请求时随机选取"),
        ("个体","自主匹配","平坦存储","自主匹配","平坦存储"),
        ("个体","自主匹配","按址调用","自主匹配","按址调用"),
        ("个体","强制匹配","强制随机","三次强制匹配","同期强制随机"),
        ("个体","换址强制匹配","换址强制随机","只在换址时强制匹配","换址时强制随机"),
        ("方法","纵向方法","无传递","仅开放父代展示","无展示"),
        ("方法","横向方法","无传递","仅开放邻系展示","无展示"),
        ("方法","两向方法","无传递","两向均开放","无展示")]
    data = []
    for study,a,b,_,_ in cases:
        stage = "个体" if study=="个体" else "后七代"
        pair,=combined(study+"配对",folder,条件=a,对照=b,指标="换址有效",世代=stage)
        change,=combined(study+"变化",folder,条件=a,对照=b)
        data.append((pair,change))
    n=int(data[0][1]["个体"])
    ns=int(data[-1][1]["个体"])
    text(45,46,"相似性匹配让独立行动更有效吗？",23,INK,True)
    text(1155,47,"人工现实  /  匿名模块实验",12,SUB,False,"right")
    text(46,90,"个体自行决定何时匹配。将它发起的匹配改成从可选模块中随机抽取，观察第 25 至 48 周期。",12.5,SUB)
    rect(45,121,1110,106,LIGHT)
    for i,(v,caption,c) in enumerate(((n,"配对初始条件",INK),(int(data[0][1]["调用变化"]),"匿名调用记录不同",TEAL),
                                     (int(data[0][1]["独立请求变化"]),"独立行动请求不同",BLUE))):
        x=70+371*i
        if i: rect(x-26,137,1.2,75,LINE)
        text(x,156,f"{v:,}",23,c,True)
        text(x,201,caption,12.5,SUB)
    text(45,270,"换址后，每千名个体有效改写增减多少次？",17,INK,True)
    text(1155,270,"点为平均差，线为近似 95% 区间",12,SUB,False,"right")
    lo,hi=608,1058
    center=(lo+hi)/2
    limit=max(5,5*ceil(max(abs(float(p[k]))*1000 for p,_ in data for k in ("下界","上界"))/5))
    def xscale(v):
        return center+v*(hi-lo)/(limit*2)
    for x,title,align in ((48,"实验条件","left"),(262,"对照","left"),(561,"请求变化人数","right"),
                          (center,"换址有效改写差值","center"),(1150,"均差","right")):
        text(x,322,title,12,SUB,True,align)
    for v in (-limit,0,limit):
        x=xscale(v)
        rect(x,346,1.5,487,"#829BA5" if not v else LINE)
        text(x,857,f"{v:+d}" if v else "0",11,SUB,False,"center")
    text(48,361,f"个体实验　每组 {n:,} 名",12,TEAL,True)
    text(48,645,f"两向传递　第 2 至 8 代，每组 {ns:,} 名",12,BLUE,True)
    rect(45,619,1110,1,LINE)
    for j,((_,_,_,left,right),(pair,change)) in enumerate(zip(cases,data)):
        color=TEAL if j<5 else BLUE
        y=403+j*48 if j<5 else 690+(j-5)*53
        text(48,y,left,12);text(262,y,right,12)
        text(561,y,f'{int(change["独立请求变化"]):,}',12,SUB,False,"right")
        a,b,mean=[float(pair[k])*1000 for k in ("下界","上界","均差")]
        ax.plot([xscale(a),xscale(b)],[y,y],color=color,lw=2.3,solid_capstyle="round")
        ax.scatter([xscale(mean)],[y],color=color,s=82,edgecolors="white",linewidths=1,zorder=4)
        text(1150,y,f"{mean:+.2f}" if abs(mean)>.00001 else "0.00",12,color,True,"right")
    rect(45,883,1110,1,LINE)
    text(45,915,"请求变化统计原址和换址两个独立窗口。右侧只比较换址后的 12 个周期，正值表示实验条件下有效改写更多。",11.5,SUB)
    text(45,953,"个体实验按初始条件配对，两向传递按完整群落配对。实验体始终自行发出动作，展示不包含记忆内容。",11.5,SUB)
    save(folder/"匿名模块实验.png")

def secondary(folder):
    ax,text,rect,save=canvas(835)
    baseline=combined("读取汇总",folder,来源="同一父代",世代="后七代")
    check=combined("复核汇总",folder)
    ix={r["条件"]:r for r in check}
    text(46,43,"把示范、代做和随机选取分开",22,INK,True)
    text(46,93,"一　同一份父代示范，改变谁能读、谁能做",15,TEAL,True)
    n=int(baseline[0]["个体"])
    text(1154,94,f"旧入口，每组 {n:,} 名后代",12,SUB,False,"right")
    text(46,131,"条形表示相对两项都关闭时的平均寿命变化，右侧为换址后的有效改写总数。",12,SUB)
    rect(45,161,1110,218,LIGHT)
    values=[(int(r["存活"])-int(baseline[0]["存活"]))/n for r in baseline]
    z=355
    rect(z,177,1.2,186,SUB)
    for i,(r,name,v) in enumerate(zip(baseline,("两项都关","只读示范","只由程序代做","读取并代做"),values)):
        y=199+48*i
        text(66,y,name,12)
        w=432*v/max(max(map(abs,values)),.1)
        if v:
            rect(z+min(w,0),y-8,max(1.8,abs(w)),16,TEAL)
        text(930,y,(f"{v:+.4f}" if v else "0")+" 周期",12,INK,True,"right")
        text(1131,y,f'{int(r["换址有效"]):,} 次',12,SUB,False,"right")
    text(46,427,"二　个体主动发起匹配后，改变候选选取方式",15,BLUE,True)
    text(1154,427,f'独立复核，每组 {int(check[0]["个体"]):,} 名个体',12,SUB,False,"right")
    text(46,467,"以自主匹配为基准。点和线表示平均寿命变化及近似 95% 配对区间。右侧为换址后有效改写总数。",12,SUB)
    items=(("自主匹配","自主匹配"),("固定抽签","固定抽签"),("查询错位","错开查询和键"),
           ("仅并列抽签","仅在同分时随机"),("自主时随机","每次请求都随机"))
    values=[]
    for name,_ in items:
        if name=="自主匹配":
            values.append((0.,0.,0.))
        else:
            r,=combined("复核配对",folder,条件="自主匹配",对照=name,指标="存活")
            values.append(tuple(-float(r[k]) for k in ("上界","均差","下界")))
    bound=max(.05,ceil(max(abs(w) for v in values for w in v)*20)/20)
    def pos(v):return 555+226*v/bound
    for v in (-bound,0,bound):
        x=pos(v)
        rect(x,501,1.4,238,SUB if not v else LINE)
        text(x,757,f"{v:+.2f}" if v else "0",11,SUB,False,"center")
    for j,((name,desc),(a,v,b)) in enumerate(zip(items,values)):
        y=520+j*50
        text(56,y,desc,12)
        ax.plot([pos(a),pos(b)],[y,y],lw=2.3,color=BLUE,solid_capstyle="round")
        ax.scatter([pos(v)],[y],color=BLUE if j else SUB,s=79,edgecolors="white",zorder=4)
        text(930,y,(f"{v:+.4f}" if v else "0")+" 周期",12,BLUE if j else SUB,True,"right")
        text(1131,y,f'{int(ix[name]["换址有效"]):,} 次',12,INK,False,"right")
    text(45,803,"两个实验的初始条件和存储布局不同，应分别与各自的基准比较。寿命收益不能单独证明经验迁移。",11.5,SUB)
    save(folder/"示范与匹配复核.png")


def priority(folder):
    ax,text,rect,save=canvas(850)
    top=combined("换址分段",folder,实验="独立复核",窗口="完整窗口")
    shift=("换址只扣预算","换址强制随机","换址强制匹配")
    names=("自主匹配","只扣一次预算","强制随机取用","强制相似匹配")
    rows={r["条件"]:r for r in top}
    n=int(rows["自主匹配"]["配对个体"])
    text(45,48,"换址时强制匹配，效果如何？",23,INK,True)
    text(1155,48,f"独立复核　每组 {n:,} 个体",13,SUB,False,"right")
    text(45,91,"四组在第 36 周期结束前完全一致。第 37 周期只干预一次，此后所有动作继续由实验体决定。",12.5,SUB)
    rect(45,124,1110,255,LIGHT)
    for x,label in ((69,"换址时的处理"),(515,"实际改变数值"),(811,"其中有效改写"),(1125,"有效改写占比")):
        text(x,155,label,12,SUB,True,"left" if x==69 else "right")
    rect(69,178,1056,1,LINE)
    for i,k in enumerate(("自主匹配",)+shift):
        v=rows[k]
        a,b=int(v["改变数值"]),int(v["有效改写"])
        y=205+i*44
        c=(INK,SUB,BLUE,TEAL)[i]
        text(69,y,names[i],13,c,True)
        for x,s in ((515,f"{a:,} 次"),(811,f"{b:,} 次"),(1125,f"{b/a:.2%}" if a else "无改写")):
            text(x,y,s,13,c,x==811,"right")
    text(45,414,"比自主匹配多了多少次有效改写？",17,INK,True)
    text(1155,414,"两个时段的增减相加即为净变化",12,SUB,False,"right")
    windows=("首周期","后十一周期","完整窗口")
    d={(r["条件"],r["窗口"]):int(r["有效改写差"]) for r in
       combined("换址分段配对",folder,实验="独立复核",对照="自主匹配")}
    scale=415/max(1,max(abs(d[k,w]) for k in shift for w in windows[:2]))
    pos,neg=TEAL,"#B94B3C"
    vals=[d[k,w]*scale for k in shift for w in windows[:2]]
    # 负向和正向共用同一单位长度，给极端比例保留轴两边的空间。
    left,right=min(0,*vals),max(0,*vals)
    resize=min(1,510/max(1,right-left))
    scale*=resize
    origin=385-left*resize
    rect(48,460,12,12,neg)
    text(73,466,"换址首周期（第 37 周期）",12,SUB)
    rect(399,460,12,12,pos)
    text(424,466,"随后 11 个周期（第 38 至 48 周期）",12,SUB)
    text(1125,466,"净变化",12,SUB,True,"right")
    rect(origin,491,1.3,193,SUB)
    for i,k in enumerate(shift):
        y=519+68*i
        text(49,y,names[i+1],13,INK,True)
        a,b,total=(d[k,w] for w in windows)
        for v,c,delta in ((a,neg,-11),(b,pos,11)):
            w=v*scale
            rect(origin+min(0,w),y+delta-8,abs(w),16,c)
            text(origin+w+(-12 if v<0 else 12),y+delta,f"{v:+d}",12,c,True,
                 "right" if v<0 else "left")
        text(1125,y,f"{total:+d} 次",14,INK,True,"right")
    rect(45,708,1110,1,LINE)
    p,=combined("换址分段配对",folder,实验="独立复核",窗口="完整窗口",条件=shift[2],对照=shift[1])
    low,mean,high=(float(p[k])*1000 for k in ("下界","均差","上界"))
    text(46,747,f"强制匹配与强制随机相差 {int(p['有效改写差']):+d} 次。每千个体均差 {mean:+.2f} 次，近似 95% 配对区间为 {low:+.2f} 至 {high:+.2f} 次。",12.6,INK,True)
    text(46,795,"占比以实际改变数值的写入为分母。每次写入有前后依赖，统计区间按个体配对计算。",12,SUB)
    save(folder/"换址干预对照.png")


if __name__=="__main__":
    main_plot(DEST)
    secondary(DEST)
    priority(DEST)
