/* 仅用于单元测试。编译时另选入口和签名，正式实验不包含以下程序。
   下列合成字节使用已知常量发出公开写入，外部无需读取私有数据。 */
static void fixture(Body *b, uint32_t seed, unsigned t) {
    Byte *a=b->raw;
    unsigned k=seed&15;
    b->pc=0;
    b->acc=7;
    if (!t) {
        a[LIVE]=3;
        a[128]=0x12; a[130]=33;
        a[144]=0xe0; a[146]=98;
        if (k==2) a[SELECT]=1;
        if (k==7) a[LIVE]=1;
        if (k==3) a[SELECT]=0;
        if (k==4) {
            a[132]=129; a[147]=1; a[148]=128;
        }
        if (k==6 || k==13) a[LIVE]=0;
        if (k==13) a[16]=87;
    }
    for (unsigned j=0; j<16; ++j) a[j]=0;
    Byte addr=t>=36 ? 16 : 0;
    if (k==8) {
        a[0]=12; a[1]=addr;
    } else if (k>=9 && k<=11) {
        a[0]=k==9 ? 0x8b : k==10 ? 0xcb : 11;
        a[1]=48; a[2]=12; a[3]=addr;
    } else if (k==12) {
        /* 两个位置相同则保留一，否则保留零。换名不改变相等关系。 */
        if (t==12) {
            a[0]=0xab; a[1]=0;
            a[2]=2; a[3]=22;
            a[4]=0xab; a[5]=1;
            a[6]=5; a[7]=22;
            a[8]=15*16+14; a[9]=23;
            a[10]=2; a[11]=24;
            a[12]=12; a[13]=addr;
        } else {
            if (!t) a[23]=0;
            a[0]=1; a[1]=24; a[2]=12; a[3]=addr;
        }
    } else if (k==13) {
        a[0]=0; a[1]=171;
        a[2]=0x4e; a[3]=0x10;
        a[4]=0x1f; a[5]=128;
        a[6]=12; a[7]=addr;
    } else {
        a[0]=0; a[1]=0xe1;
        unsigned j=2;
        if (k==5 || k==7) {
            a[j++]=k==5 ? 0x8e : 0xbe;
            a[j++]=0;
        }
        a[j++]=k==4 ? 0x8f : k==1 ? 0x4f : 0x1f;
        a[j++]=k==1 ? 0 : 128;
        a[j++]=12; a[j]=addr;
    }
}
