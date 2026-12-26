/* 观察与模仿的独立入口。教师和每名学生均独占分区，只读入公开演示。 */
#include <stdint.h>
#define CONTINUITY
#include "world.h"
#include "organism.h"

enum { TEACHER=0, TWIN=1, ALONE=2, WATCH=3, MIXED_ORDER=4, EFFECTS=5,
       COPY=6, SHUFFLED_COPY=7, OTHER_COPY=8, DEMO=12 };
typedef struct { Byte addr, value, scene[16]; } Frame;
typedef struct {
    Event event;
    Byte count, reflex;
#ifdef FEEDBACK
    Byte echoes;
#endif
} Row;
typedef struct {
    uint32_t stamp, seed, arm, observed, elapsed, fuel;
    Byte final[CELLS];
    Row rows[LIMIT];
} Imitation;
#ifdef FEEDBACK
_Static_assert(sizeof(Row)==15, "echo layout");
#else
_Static_assert(sizeof(Row)==14, "layout");
#endif
_Static_assert(sizeof(Imitation)==72+LIMIT*sizeof(Row), "report");
_Static_assert(sizeof(Frame)*DEMO<=4096, "input");

#include "initial.h"

/* 老师只看始终开放的第一库，固定追随右邻。两种低位习惯不参与发放判据。 */
static Request teacher(const Byte *visible, unsigned phase, unsigned style) {
    Request r={.kind=WRITE, .cost=SLICE, .addr=phase%WIDTH};
    r.value=(visible[(r.addr+1)%WIDTH]&192u)|style;
    if (r.value==visible[r.addr]) r.value^=32;
    return r;
}

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t ticks) {
    unsigned arm=mode==16 ? OTHER_COPY : mode;
    Imitation *out=(void *)0x20000;
    Body *body=(void *)0x30000;
    const Frame *tape=(void *)0x31000;
    unsigned early=0;
#ifdef FEEDBACK
    /* 只增加读端口，不改变学生选择的下一次操作，也不向学生提供来源或得分。 */
    arm=((const Byte *)tape)[sizeof(Frame)*DEMO];
    unsigned sense=mode%4;
    early=mode/4;
    Byte last[4]={0};
    if (ticks!=LIMIT || sense>2 || early>1 || arm<ALONE || arm>SHUFFLED_COPY || arm==EFFECTS) {
#else
    if (ticks!=LIMIT || arm>OTHER_COPY) {
#endif
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    World w={0};
    w.life[0]=LIFE;
    w.fuel=SLICE*LIMIT;
    unsigned style=1+draw(seed,100,30);
    if (arm==TWIN) style=31-style;
    if (arm>TWIN) fill(body->raw,256,seed^0x9e3779b9u);
    unsigned t=0;
    for (; t<LIMIT && w.life[0]; ++t) {
        unsigned phase=t<36 ? t%DEMO : t-36;
        unsigned clock=phase+(t>=24 ? 3 : 0);
        if (phase==0) {
            uint32_t src=t<24 ? seed : seed^(t==24 ? 0xa5a5a5a5u : 0x3c3c3c3cu);
            fill(w.cells,CELLS,src);
        }
        /* 总池只开放一次。原入口仍在撤离时才开放。 */
        if (t==(early ? 0 : DEMO)) w.pool=LIFE;
        advance(&w,phase);
        Byte visible[64]={0};
        for (unsigned j=0; j<CELLS; ++j)
            if (allowed(j,clock)) visible[j]=w.cells[j];
        Byte pulse=pressure(COUPLED,t,w.life[0]);
        Request r={0};
        unsigned reflex=0;
        if (arm<=TWIN) {
            r=teacher(visible,phase,style);
        } else {
            /* 演示端只有 16 个只读位置，撤离后全部恢复原有的零输入。 */
            for (unsigned j=0; j<WIDTH && t<DEMO; ++j)
                visible[CELLS+j]=tape[t].scene[j];
            r=step(body,visible,pulse,COUPLED,SLICE
#ifdef FEEDBACK
                   ,sense ? last : 0
#endif
                   );
            if (t<DEMO) {
                unsigned q=draw(seed,3*t,100);
                /* 先执行原有计算。替换只发生在行动出口，未改写成员的任何字节。 */
                if (q<15) {
                    r.kind=WRITE;
                    r.addr=draw(seed,3*t+1,64);
                    r.value=draw(seed,3*t+2,256);
                    reflex=1;
                } else if (arm>=COPY && q<75) {
                    r.kind=WRITE;
                    r.addr=tape[t].addr;
                    r.value=tape[t].value;
                    reflex=2;
                }
            }
        }
        unsigned rule=(t>=36 || (t>=24 && (r.addr&1))) ? 2 : 1;
        Event e=settle(&w,t,0,1,r,pulse,clock,rule);
#ifdef FEEDBACK
        if (sense==1) {
            last[0]=r.kind; last[1]=r.addr; last[2]=r.value;
            last[3]=e.kind>=WRITE;
        }
#ifdef COUNT_ACCESS
        out->rows[t].echoes=r.echoes;
#endif
#endif
        out->rows[t].event=e;
#ifdef COUNT_ACCESS
        out->rows[t].count=r.reads[3];
        out->rows[t].reflex=reflex;
#else
        (void)reflex;
#endif
    }
    out->seed=seed;
    out->arm=arm;
#ifdef COUNT_ACCESS
    out->observed=1;
#endif
    out->elapsed=t;
    out->fuel=w.fuel;
    for (unsigned j=0; j<CELLS; ++j) out->final[j]=w.cells[j];
#ifdef FEEDBACK
    out->arm=arm+16*mode;
    if (!w.life[0]) out->stamp=0x41524631;
#else
    if (!w.life[0]) out->stamp=0x41524931;
#endif
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
