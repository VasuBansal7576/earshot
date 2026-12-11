/* Independent development probe. Provide a timely, silent candidate so RAW
 * fallback cannot accidentally pass the measurement with both gains muted. */
#include "../core/adapter.h"
void route(const float *x,float *y,int *classes,int blocks){
    static const float empty[192]={0};
    pipeline_cfg c={.speech_db=-120,.rest_db=-120,.ceiling_dbfs=-6,.fit_profile="normal"};
    pipeline_stats st;
    float scratch[192];
    safety_init();
    pipeline_init(&c);
    for(int i=0;i<260;i++)pipeline_process(empty,empty,2,0,scratch,&st);
    for(int i=0;i<blocks;i++){
        classes[i]=safety_process(x+i*192);
        pipeline_process(x+i*192,empty,2,classes[i],y+i*192,&st);
    }
}
