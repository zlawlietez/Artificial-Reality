/* 两个成员分别看一位。只有第二个成员能在第二拍作答，世界不接受其他写入。 */
#include <stdint.h>
#define QUESTIONS
#include "world.h"
#include "organism.h"
#include "initial.h"

enum { CLOSED, PARTNER, OWN, UNRELATED };
typedef struct { Byte cost, answer, gain, life, pool, pulse, reads; } Tick;
typedef struct {
    uint32_t stamp, seed, mode, observed, elapsed, fuel;
    Tick row[LIMIT];
} Result;
_Static_assert(sizeof(Result)==24+7*LIMIT, "layout");

static void present(Byte *input, Byte bit, Byte signal) {
    for (unsigned j=0; j<CELLS; ++j) input[j]=bit;
    for (unsigned j=CELLS; j<64; ++j) input[j]=signal;
}

static Byte forward(unsigned mode, Request left, Request right) {
    if (mode==CLOSED) return 0;
    Request r=mode==OWN ? right : left;
    return r.kind ? r.value : 0;
}

/* 用两份已知合成程序检查完整路径。它们从不进入正式样本或接触正式个体。 */
static int control(void) {
    unsigned correct[2]={0};
    for (unsigned mode=0; mode<2; ++mode) {
        for (unsigned k=0; k<4; ++k) {
            Body a={.raw={11,0,12,0}};
            Body b={.raw={11,0,2,200,12,0,11,48,5,200,12,0}};
            Byte input[64], x=k>>1, y=k&1;
            present(input,x,0);
            Request l=step(&a,input,0,COUPLED,SLICE);
            present(input,y,0);
            Request r=step(&b,input,0,COUPLED,SLICE);
            present(input,y,forward(mode,l,r));
            Request z=step(&b,input,0,COUPLED,SLICE);
            if (z.kind!=WRITE) return 0;
            correct[mode]+=z.value==(x^y);
        }
    }
    return correct[CLOSED]==2 && correct[PARTNER]==4;
}

__attribute__((section(".entry"),noreturn))
void boot(uint32_t seed, uint32_t mode, uint32_t ticks) {
    Result *out=(void *)0x20000;
    Body *b=(void *)0x30000;
    const Byte *items=(void *)0x31000;
    if (mode>UNRELATED || ticks!=LIMIT || !control()) {
        __asm__ volatile ("hlt" ::: "memory");
        __builtin_unreachable();
    }
    fill(b[0].raw,256,draw(seed,51,0xffffffffu));
    fill(b[1].raw,256,draw(seed,52,0xffffffffu));
    unsigned t=0, fuel=2*SLICE*LIMIT;
    Byte life=LIFE, pool=LIFE, signal=0;
    for (; t<LIMIT && life; ++t) {
        Byte q=items[t/2], x=q&1, y=(q>>1)&1, spare=(q>>2)&1;
        Byte input[64], pulse=pressure(COUPLED,t,life);
        present(input,mode==UNRELATED ? spare : x,0);
        Request left=step(b,input,pulse,COUPLED,SLICE);
        present(input,y,t%2 ? signal : 0);
        Request right=step(b+1,input,pulse,COUPLED,SLICE);
        Tick row={.cost=left.cost+right.cost, .pulse=pulse};
        if (!(t%2)) {
            signal=forward(mode,left,right);
        } else {
            /* 首拍结束前不发放任何资源。沉默没有补给，不对成员显示判据或答案。 */
            if (right.kind) {
                row.answer=1+(right.value&1);
                if (pool && row.answer-1==(x^y)) {
                    row.gain=1;
                    ++life;
                    --pool;
                }
            }
            signal=0;
        }
        fuel-=row.cost;
        row.life=--life;
        row.pool=pool;
#ifdef COUNT_ACCESS
        row.reads=left.reads[3]+right.reads[3];
#endif
        out->row[t]=row;
    }
    out->seed=seed;
    out->mode=mode;
    out->elapsed=t;
    out->fuel=fuel;
#ifdef COUNT_ACCESS
    out->observed=1;
#endif
    if (!life) out->stamp=0x41524a31;
    __asm__ volatile ("hlt" ::: "memory");
    __builtin_unreachable();
}
