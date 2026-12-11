#include "agc.h"
void agc_run(const float *x,float *y,double *g,int blocks,double target){
 EarshotAGC s;earshot_agc_init(&s,target);
 for(int k=0;k<blocks;k++)g[k]=earshot_agc_process(&s,x+192*k,y+192*k);
}
