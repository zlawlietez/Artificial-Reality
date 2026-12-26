/* 独立来宾。每个位置只执行原始解释器，共用一份世界、寿命和补给。 */
#include <stdint.h>
#define CONTINUITY
#include "world.h"
#include "organism.h"

enum { MEMBERS=100, RANDOM_KEY=0, PLURALITY=1, EXPLORE=2 };
typedef struct {
    Byte addr[MEMBERS], value[MEMBERS], votes[MEMBERS];
    unsigned size, high;
} Ballot;

typedef struct {
    uint16_t cost;
    Byte kind, addr, before, after, gain, life, pool, pulse, choice, lower;
} Outcome;

typedef struct {
    uint32_t stamp, seed, mode, observed, elapsed, fuel;
    Byte final[CELLS];
    Outcome rows[LIMIT];
} GroupReport;
_Static_assert(sizeof(Outcome)==12 && sizeof(GroupReport)==72+LIMIT*12, "layout");
_Static_assert(sizeof(Body)*MEMBERS <= 0x7000 && sizeof(GroupReport)<=65536, "capacity");

static void fill(Byte *p, unsigned size, uint32_t x) {
    for (unsigned i=0; i<size; ++i) {
        x = x*1664525u + 1013904223u;
        p[i] = x >> 24;
    }
}

/* 同种同周期共享抽签。探索开关与候选抽签分流，不随先前分歧消耗序列。 */
static unsigned draw(uint32_t seed, unsigned t, unsigned lane, unsigned bound) {
    uint32_t x = seed ^ ((2*t+lane+1)*0x9e3779b9u);
    for (;;) {
        uint32_t z = x;
        z ^= z>>16; z *= 0x7feb352du;
        z ^= z>>15; z *= 0x846ca68bu;
        z ^= z>>16;
        if (z >= (0u-bound)%bound) return z%bound;
        ++x;
    }
}

static void propose(Ballot *b, Request r) {
    if (!r.kind) return;
    /* 只有一个对外身份，转赠与普通写入的受益者相同。没有权限或收益预筛。 */
    unsigned j=0;
    while (j<b->size && (b->addr[j]!=r.addr || b->value[j]!=r.value)) ++j;
    if (j==b->size) {
        b->addr[j]=r.addr;
        b->value[j]=r.value;
        b->votes[j]=0;
        ++b->size;
    }
    if (++b->votes[j]>b->high) b->high=b->votes[j];
}

/* 对照在不同候选中均抽。另两组只在并列最高中均抽，探索触发时改在低票候选中均抽。 */
static Request decide(const Ballot *b, unsigned arm, uint32_t seed, unsigned t,
                      Byte *choice, Byte *lower) {
    Request r={0};
    *choice=*lower=0;
    if (!b->size) return r;
    unsigned top=0;
    for (unsigned i=0; i<b->size; ++i) top += b->votes[i]==b->high;
    *choice=top<b->size;
    unsigned jump = arm==EXPLORE && *choice && draw(seed,t,1,100)<15;
    unsigned count = arm==RANDOM_KEY ? b->size : jump ? b->size-top : top;
    unsigned pick=draw(seed,t,0,count);
    for (unsigned i=0; i<b->size; ++i) {
        unsigned minority=b->votes[i]<b->high;
        if (arm!=RANDOM_KEY && minority!=jump) continue;
        if (pick) { --pick; continue; }
        *lower=minority;
        r.kind=WRITE;
        r.addr=b->addr[i];
        r.value=b->value[i];
        break;
    }
    return r;
}

/* 合成票只用于入口自检，不接触任何真实成员。两项并列最高，另一项低票。 */
static int control(void) {
    Ballot b={0};
    Byte opportunity, lower;
    if (decide(&b,EXPLORE,1,0,&opportunity,&lower).kind) return 0;
    propose(&b,(Request){.kind=QUIET});
    propose(&b,(Request){.kind=WRITE,.addr=1,.value=3});
    propose(&b,(Request){.kind=TRANSFER,.addr=1,.value=3});
    propose(&b,(Request){.kind=WRITE,.addr=1,.value=4});
    propose(&b,(Request){.kind=WRITE,.addr=1,.value=4});
    propose(&b,(Request){.kind=WRITE,.addr=63,.value=3});
    if (b.size!=3 || b.high!=2) return 0;
    unsigned seen=0;
    for (unsigned t=0; t<96; ++t) {
        Request a=decide(&b,PLURALITY,17,t,&opportunity,&lower);
        if (!opportunity || lower || a.addr!=1 || (a.value!=3 && a.value!=4)) return 0;
        seen |= a.value==3 ? 1u : 2u;
        Request x=decide(&b,EXPLORE,17,t,&opportunity,&lower);
        if (draw(17,t,1,100)<15) {
            if (!lower || x.addr!=63 || x.value!=3) return 0;
            seen |= 4u;
        } else if (lower || x.addr!=a.addr || x.value!=a.value) return 0;
        if (decide(&b,RANDOM_KEY,17,t,&opportunity,&lower).addr==63) seen |= 8u;
    }
    return seen==15;
}

#ifdef SIGNALS
#include "signals.h"
#endif

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t ticks) {
    GroupReport *out=(void *)0x20000;
    Body *body=(void *)0x30000;
#ifdef SIGNALS
    unsigned arm=PLURALITY, link=mode&15u, limited=mode>>4;
    Byte mail[2][MEMBERS]={0};
    if (ticks!=LIMIT || link>CUT || !control() || !link_control()) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    unsigned n=MEMBERS;
#else
    unsigned arm=mode&3, size=mode&~3u;
    if (arm>EXPLORE || (size!=0 && size!=4 && size!=16) || ticks!=LIMIT || !control()) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    unsigned n=size==0 ? 1 : size==4 ? 3 : MEMBERS;
#endif
    World w={0};
    w.life[0]=w.pool=LIFE;
    w.fuel=SLICE*LIMIT*n;
    fill(w.cells,CELLS,seed);
    for (unsigned i=0; i<n; ++i) {
        fill(body[i].raw,256,seed^(0x9e3779b9u*(i+1)));
        body[i].pc=body[i].acc=0;
    }
    unsigned t=0;
    for (; t<LIMIT && w.life[0]; ++t) {
        if (t==16) fill(w.cells,CELLS,seed^0xa5a5a5a5u);
        unsigned clock=t+(t>=16 ? 3 : 0);
        advance(&w,t);
        Byte visible[64]={0};
        for (unsigned j=0; j<CELLS; ++j)
            if (allowed(j,clock)) visible[j]=w.cells[j];
        Byte pulse=pressure(COUPLED,t,w.life[0]);
        Ballot b={0};
        unsigned spent=0;
#ifdef SIGNALS
        unsigned distance=offset_of(seed,t,link);
#endif
        for (unsigned i=0; i<n; ++i) {
#ifdef SIGNALS
            Byte input[64];
            receive(input,visible,mail[t%2],i,distance,link,limited,t);
            Request r=step(body+i,input,pulse,COUPLED,SLICE);
            /* 只传对外请求的数值，不传地址、身份、票数或是否获得补给。静默按零处理。 */
            mail[1-t%2][i]=r.kind ? r.value : 0;
#else
            Request r=step(body+i,visible,pulse,COUPLED,SLICE);
#endif
            spent+=r.cost;
            propose(&b,r);
        }
        Byte choice, lower;
        Request action=decide(&b,arm,seed,t,&choice,&lower);
        /* 统一扣掉所有提案成本。群体动作不另占成员指令，生命周期只结算一次。 */
        w.fuel-=spent;
        Event e=settle(&w,t,0,1,action,pulse,clock,t<32 ? 1 : 2);
        Outcome *row=out->rows+t;
        *row=(Outcome){.cost=spent,.kind=e.kind,.addr=e.addr,.before=e.before,
            .after=e.after,.gain=e.gain,.life=e.remaining,.pool=e.pool,.pulse=pulse};
#ifdef COUNT_DECISIONS
        row->choice=choice;
        row->lower=lower;
#endif
    }
    out->seed=seed;
    out->mode=mode;
#ifdef COUNT_DECISIONS
    out->observed=1;
#endif
    out->elapsed=t;
    out->fuel=w.fuel;
    for (unsigned i=0; i<CELLS; ++i) out->final[i]=w.cells[i];
#ifdef SIGNALS
    if (!w.life[0]) out->stamp=0x41525331;
#else
    if (!w.life[0]) out->stamp=0x41524331;
#endif
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
