/* 仅在无设备来宾使用。全部可写持久记忆仍为 256 字节，另有原来两枚寄存器。
   前半为可修改的字节程序和工作区，后半为平坦存储或八个匿名槽。
   程序能改写活跃位、忽略位和候选范围。没有寻址观察记录的操作。 */
enum {
    FLAT, DIRECT, FREE_MATCH, RANDOM_MATCH, FIRST_MATCH, FIRST_RANDOM, CHARGE,
    FORGET, CLOSED, NO_MERGE, LATE_MATCH, LATE_RANDOM, LATE_CHARGE, CONDITIONS,
    SELECT=120, IGNORE=121, LIVE=122, SLOTS=8, SPAN=16, WINDOW=12
};
#ifdef ROUTE_CHECK
enum { FIXED_DRAW=CONDITIONS, MISALIGN, BREAK_TIES, CHECK_LIMIT };
#endif
typedef struct {
    Byte content[48], up[12], across[12], condition;
} Input;
typedef struct {
    Event event;
    Byte show;  /* 自选的公开展示，与观察开关无关 */
    Byte up, across, content, calls[SLICE];  /* 可关闭的匿名端口观测 */
} Sample;
typedef struct {
    Byte labels[SLOTS], count;
} PublicNames;
typedef struct {
    unsigned tick, individual, condition;
    const Input *input;
    PublicNames *names;
    Sample *out;
#ifdef COUNT_ACCESS
    unsigned calls;
#endif
} Ports;
_Static_assert(sizeof(Body)==258 && sizeof(Input)==73 && sizeof(Sample)==24, "budget");

static Byte *slot(Body *b, unsigned i) {
    return b->raw+128+i*SPAN;
}

static Byte difference(Byte a, Byte b, Byte skip, unsigned distance) {
    a &= ~skip;
    b &= ~skip;
    if (distance) return a>b ? a-b : b-a;
    unsigned x=a^b, n=0;
    for (; x; x>>=1) n+=x&1;
    return n;
}

/* 至多比较八个字节键。直接指定、请求匹配、忽略所有候选都由个体字节决定。
   匹配只返回槽位供本条操作使用，分数和条件均不对外。 */
static unsigned choose(Body *b, Ports *p, unsigned preferred, Byte query,
                       unsigned distance, unsigned random, unsigned cost) {
    Byte eligible=b->raw[LIVE]&b->raw[SELECT];
    unsigned best=SLOTS, score=256, n=0;
#ifdef ROUTE_CHECK
    /* 单独的复核映像，只改变显式请求匹配后处理候选的方式。 */
    unsigned check=p->input->condition;
    Byte tied=0;
    if (check==MISALIGN) query^=1+draw(p->individual,2100,255);
#endif
    for (unsigned j=0; j<SLOTS; ++j) {
        unsigned i=(preferred+j)&7;
        if (!(eligible & (1u<<i))) continue;
        ++n;
        Byte *s=slot(b,i);
        unsigned d=difference(query,s[0],s[1]|b->raw[IGNORE],distance);
#ifdef ROUTE_CHECK
        if (d<score) tied=0;
        if (d<=score) tied|=1u<<i;
#endif
        if (d<score) {
            best=i;
            score=d;
        }
    }
#ifdef ROUTE_CHECK
    if (check==BREAK_TIES) {
        eligible=tied;
        n=0;
        for (unsigned i=0; i<SLOTS; ++i) n+=(tied>>i)&1;
        random=1;
    }
    if (check==FIXED_DRAW) random=1;
#endif
    if (random && n) {
#ifdef ROUTE_CHECK
        unsigned stream=1000+p->tick*SLICE+cost;
        if (check==FIXED_DRAW) stream=2101;
        unsigned k=draw(p->individual,stream,n);
#else
        unsigned k=draw(p->individual,1000+p->tick*SLICE+cost,n);
#endif
        for (unsigned i=0; i<SLOTS; ++i)
            if ((eligible & (1u<<i)) && !k--) return i;
    }
    return best;
}

/* 一个槽的任意字节都可直接写入。新建键值、合并共同位、清空均需显式指令。
   普通位运算、条件跳转和逐字节操作仍可自行组合其他方法。 */
static void edit(Body *b, unsigned op, Byte arg, unsigned kind) {
    unsigned i=(arg>>4)&7, offset=arg&15;
    Byte *s=slot(b,i);
    Byte x=b->raw[arg&127], mask=1u<<i;
    if (op>=12) {
        switch (op) {
            case 12: b->acc=difference(b->acc,x,0,0); break;
            case 13: b->acc=difference(b->acc,x,0,1); break;
            case 14: b->acc &= x; break;
            case 15: b->acc = b->acc==x; break;
        }
    } else if (kind==FLAT || op<4) {
        s[offset]=b->acc;
        if (kind!=FLAT) b->raw[LIVE]|=mask;
    } else if (op==11) {
        for (unsigned j=0; j<SPAN; ++j) s[j]=0;
        b->raw[LIVE]&=~mask;
    } else if (op>=8 && (b->raw[LIVE]&mask)) {
        if (kind!=NO_MERGE) s[1]|=s[0]^b->acc;
    } else {
        s[0]=b->acc;
        s[1]=0;
        s[2]=x;
        b->raw[LIVE]|=mask;
    }
}

static void call_port(Ports *p, unsigned i, unsigned offer, unsigned matched) {
    /* 只有带展示位的主动调用可占用一帧。外发按本窗口首次出现次序另起名，
       不传真实编号、匹配条件、键值、调用栈或返回值。 */
    if (offer && !p->out->show && (p->tick<12 || (p->tick>=24 && p->tick<36))) {
        if (!p->names->labels[i]) p->names->labels[i]=++p->names->count;
        p->out->show=p->names->labels[i]+(matched ? 16 : 0);
    }
#ifdef COUNT_ACCESS
    /* 观察者使用与展示完全分离的局部编号。所有写入均不影响调度。 */
    unsigned offset=draw(p->individual,800,8);
    unsigned stride=1+2*draw(p->individual,801,4);
    p->out->calls[p->calls++]=1+((i*stride+offset)&7);
#endif
}

static void recall(Body *b, Ports *p, unsigned op, Byte arg, Request *r) {
    unsigned kind=p->condition;
    if (kind==FLAT) {
        b->acc=b->raw[128+(arg&127)];
        return;
    }
    if (kind==CLOSED && p->tick>=24) {
        b->acc=0;
        return;
    }
    unsigned i=(arg>>4)&7;
    unsigned matched=(op&1) && kind!=DIRECT;
    if (matched)
        i=choose(b,p,i,b->acc,(op>>1)&1,kind==RANDOM_MATCH,r->cost);
    if (i>=SLOTS || !(b->raw[LIVE]&(1u<<i))) {
        b->acc=0;
        return;
    }
    /* 可把已有调用组合起来。每个额外环节再花一个单位，含首项最多四项。
       组合只对本人的累加器运算，不能发出世界动作或执行原生代码。 */
    for (unsigned depth=0; ; ++depth) {
        Byte *s=slot(b,i);
        call_port(p,i,arg&128,matched && !depth);
        if (!(op&8)) {
            b->acc=s[(op&5) ? 2 : (arg&15)];
            break;
        }
        switch (s[3]&3) {
            case 0: b->acc=s[2]; break;
            case 1: b->acc+=s[2]; break;
            case 2: b->acc^=s[2]; break;
            case 3: b->acc&=s[2]; break;
        }
        if (!(s[4]&128) || depth>=3 || r->cost>=SLICE) break;
        i=s[4]&7;
        if (!(b->raw[LIVE]&(1u<<i))) break;
        ++r->cost;
    }
}

static Byte receive(Ports *p, Byte code, Byte arg, const Byte *visible) {
    unsigned addr=arg&63;
    if (!(code&128) && addr<CELLS) return visible[addr];
    if (p->tick<12 || p->tick>=24) return 0;
    unsigned j=p->tick-12;
    if (!(code&128)) {
#ifdef COUNT_ACCESS
        ++p->out->content;
#endif
        return p->input->content[4*j+(addr&3)];
    }
    if (code&32) j=arg%12;
    if (code&64) {
#ifdef COUNT_ACCESS
        ++p->out->across;
#endif
        return p->input->across[j];
    }
#ifdef COUNT_ACCESS
    ++p->out->up;
#endif
    return p->input->up[j];
}

static Request decide(Body *b, Ports *p, const Byte *visible, unsigned base, Byte pulse) {
    Request r={0};
    unsigned kind=p->condition;
    b->acc^=pulse;
    /* 仅对照组在任务窗口起点强制占用一个单位。仍由本人发出所有动作。 */
    if ((kind>=FIRST_MATCH && kind<=CHARGE && (p->tick==12 || p->tick==24 || p->tick==36)) ||
        (kind>=LATE_MATCH && p->tick==36)) {
        ++r.cost;
        if (kind!=CHARGE && kind!=LATE_CHARGE) {
            unsigned i=choose(b,p,0,visible[base],0,kind==FIRST_RANDOM || kind==LATE_RANDOM,r.cost);
            if (i<SLOTS) {
                call_port(p,i,0,1);
                b->acc=slot(b,i)[2];
            }
        }
    }
    while (r.cost<SLICE) {
        Byte code=b->raw[b->pc];
        Byte arg=b->raw[(b->pc+1)&127];
        b->pc=(b->pc+2)&127;
        Byte x=b->raw[arg&127];
        ++r.cost;
        switch (code&15) {
            case 0: b->acc=arg; break;
            case 1: b->acc=x; break;
            case 2: b->raw[arg&127]=b->acc; break;
            case 3: b->acc+=x; break;
            case 4: b->acc-=x; break;
            case 5: b->acc^=x; break;
            case 6: b->acc&=x; break;
            case 7: b->acc|=x; break;
            case 8: b->acc<<=x&7; break;
            case 9: b->acc>>=x&7; break;
            case 10: if (b->acc) b->pc=arg&127; break;
            case 11: b->acc=receive(p,code,arg,visible); break;
            case 12: case 13:
                r.kind=(code&15)==12 ? WRITE : TRANSFER;
                r.addr=arg&63;
                r.target=arg>>6;
                r.value=b->acc;
                return r;
            case 14: edit(b,code>>4,arg,kind); break;
            case 15: recall(b,p,code>>4,arg,&r); break;
        }
    }
    return r;
}
