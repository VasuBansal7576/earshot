/* Batch-only bus for the listening lab. Raw stereo blocks on stdin. All twenty
 * aligned mono estimates on stdout. No authority over real-time playback. */
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <string.h>
#include "agc.h"
int multi_init(const char *,int);
int multi_step(const float *,float *,unsigned);
int main(int argc,char **argv){
    int live=argc==2&&!strcmp(argv[1],"--live-model");
    if(argc!=1&&!live)return 9;
    if(multi_init("/data/earshot/models/big",live))return 1;
    if(setgid(65534)||setuid(65534))return 2;
    EarshotAGC agc;earshot_agc_init(&agc,.00517173);
    float in[192],scaled[192],stems[20*96];
    double prev=1;
    for(int b=0;b<=2001;b++){
        size_t n=fread(in,sizeof(float),192,stdin);
        if(n==0&&feof(stdin))return fflush(stdout)!=0;
        if(n!=192)return 3;
        for(int i=0;i<192;i++)if(!isfinite(in[i])||fabsf(in[i])>1)return 4;
        double gain=earshot_agc_process(&agc,in,scaled);
        if(multi_step(scaled,stems,(1u<<20)-1))return 5;
        for(int j=0;j<20*96;j++){
            stems[j]/=(float)(j%96<64?prev:gain);
            if(!isfinite(stems[j]))return 6;
        }
        if(fwrite(stems,sizeof(float),20*96,stdout)!=20*96)return 7;
        prev=gain;
    }
    return 8;
}
