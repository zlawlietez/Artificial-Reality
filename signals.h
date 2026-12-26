/* 仅在传信入口启用。原解释器每个成员只可读到一份按可见性裁剪的副本。 */
enum { DISCONNECTED=0, SELF=1, RING=2, SHIFT=3, CUT=4 };

static unsigned offset_of(uint32_t seed, unsigned t, unsigned link) {
    /* 位移不为零，且与固定邻居属于同一可见性类别，逐轮均为一一对应。 */
    if (link==SHIFT) return 1+4*draw(seed,t+128,0,25);
    return link==SELF ? 0 : 1;
}

static void receive(Byte *input, const Byte *world, const Byte *previous,
                    unsigned me, unsigned distance, unsigned link,
                    unsigned limited, unsigned t) {
    for (unsigned j=0; j<CELLS; ++j)
        input[j]=!limited || j%4==me%4 ? world[j] : 0;
    Byte value=0;
    if (t && link!=DISCONNECTED && !(link==CUT && t>=32))
        value=previous[(me+MEMBERS-distance)%MEMBERS];
    for (unsigned j=CELLS; j<64; ++j) input[j]=value;
}

/* 只用独立的已知样本。验证读出上周期的相邻输出、回传、切断、遮挡和环首回绕。 */
static int link_control(void) {
    Byte world[64]={7,9}, previous[MEMBERS]={31}, input[64];
    previous[MEMBERS-1]=93;
    receive(input,world,previous,0,1,RING,1,0);
    if (input[0]!=7 || input[1] || input[48]) return 0;
    receive(input,world,previous,0,1,RING,0,1);
    Body test={.raw={11,48,12,0}};
    Request r=step(&test,input,0,COUPLED,SLICE);
    if (input[1]!=9 || r.kind!=WRITE || r.value!=93) return 0;
    receive(input,world,previous,0,0,SELF,0,1);
    if (input[63]!=31) return 0;
    receive(input,world,previous,0,1,CUT,0,31);
    if (input[48]!=93) return 0;
    receive(input,world,previous,0,1,CUT,0,32);
    if (input[48]) return 0;
    for (unsigned t=0; t<96; ++t) {
        unsigned d=offset_of(17,t,SHIFT);
        if (d%4!=1 || d>=MEMBERS) return 0;
    }
    return 1;
}
