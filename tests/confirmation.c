/* Exercise the actual adapter. Pure-tone devices have no second harmonic. */
#include "../core/adapter.h"
#include "../core/safety.h"
#include <stdio.h>

static int trial(int kind) {
    float x[192];
    safety_init();
    double phase=0;
    int seen=0;
    for(int b=0;b<1000;b++){
        for(int i=0;i<96;i++){
            double t=(b*96+i)/16000., f=3100, level=.2;
            switch(kind){
                case 0:f=900+200*sin(2*ES_PI*.8*t);break;
                case 1:f=1000+400*sin(2*ES_PI*2.8*t);break;
                case 2:if(t>=2.5 || fmod(t,1)>=.5)level=0;break;
                case 3:if(t>=.7 || fmod(t,.2)>=.1)level=0;break;
                case 4:f=1200+20*sin(2*ES_PI*5*t);break;
            }
            phase+=2*ES_PI*f/16000;
            x[2*i]=x[2*i+1]=(float)(level*sin(phase));
        }
        int cls=safety_process(x);
        if(cls)seen=cls;
    }
    return seen;
}
int main(void) {
    const int expected[]={1,1,2,3,0};
    int errors=0;
    for(int i=0;i<5;i++) {
        int actual=trial(i);
        printf("tone %d expected=%d observed=%d\n",i,expected[i],actual);
        errors+=expected[i]!=actual;
    }
    return errors!=0;
}
