#include "fit.h"
#include <string.h>
static const double bands[6] = {250, 500, 1000, 2000, 4000, 6000};
void fit_nalr_gains(const double *hl, double *g) {
    const double bias[6] = {-17, -8, 1, -1, -2, -2};
    double cl = hl[1] + hl[2] + hl[3], max = 0;
    for (int i = 0; i < 6; i++)
        max = fmax(max, hl[i]);
    double x = cl <= 180 ? .05 * cl : 9 + .116 * (cl - 180);
    for (int i = 0; i < 6; i++)
        g[i] = max <= 0 ? 0 : fmax(0, x + .31 * hl[i] + bias[i]);
}
static double target(const double *g, double f) {
    if (f <= bands[0])
        return es_gain(g[0]);
    if (f >= bands[5])
        return es_gain(g[5]);
    for (int i = 0; i < 5; i++)
        if (f <= bands[i + 1]) {
            double t = (f - bands[i]) / (bands[i + 1] - bands[i]);
            return (1 - t) * es_gain(g[i]) + t * es_gain(g[i + 1]);
        }
    return 1;
}
static void design(double *h, const double *g) {
    const int mid = (FIT_TAPS - 1) / 2, grid = 1024;
    for (int n = 0; n < FIT_TAPS; n++) {
        double sum = 0;
        for (int k = 0; k <= grid; k++) {
            double f = 8000.0 * k / grid, w = k == 0 || k == grid ? .5 : 1;
            sum += w * target(g, f) * cos(ES_PI * k * (n - mid) / grid);
        }
        h[n] = sum / grid * (.54 - .46 * cos(2 * ES_PI * n / (FIT_TAPS - 1)));
    }
    /* Minimum-norm symmetric correction pins all six analytic band responses.
     * This deliberately differs from the 44.1 kHz pyclarity FIR fixture. */
    double a[6][7] = {{0}};
    for (int i = 0; i < 6; i++) {
        double actual = 0;
        for (int n = 0; n < FIT_TAPS; n++)
            actual += h[n] * cos(2 * ES_PI * bands[i] * (n - mid) / ES_RATE);
        a[i][6] = es_gain(g[i]) - actual;
        for (int j = 0; j < 6; j++)
            for (int n = 0; n < FIT_TAPS; n++)
                a[i][j] += cos(2 * ES_PI * bands[i] * (n - mid) / ES_RATE) *
                           cos(2 * ES_PI * bands[j] * (n - mid) / ES_RATE);
    }
    for (int i = 0; i < 6; i++) {
        double v = a[i][i];
        for (int j = i; j < 7; j++)
            a[i][j] /= v;
        for (int k = 0; k < 6; k++)
            if (k != i) {
                v = a[k][i];
                for (int j = i; j < 7; j++)
                    a[k][j] -= v * a[i][j];
            }
    }
    for (int n = 0; n < FIT_TAPS; n++)
        for (int j = 0; j < 6; j++)
            h[n] += a[j][6] * cos(2 * ES_PI * bands[j] * (n - mid) / ES_RATE);
}
int fit_init(Fit *s, const double *left, const double *right) {
    memset(s, 0, sizeof(*s));
    s->bypass = 1;
    s->compressor = 1;
    for (int e = 0; e < 2; e++) {
        const double *hl = e ? right : left;
        if (!hl)
            return -1;
        for (int i = 0; i < 6; i++)
            if (!isfinite(hl[i]) || hl[i] < 0 || hl[i] > 120)
                return -1;
        fit_nalr_gains(hl, s->gains_db[e]);
        design(s->taps[e], s->gains_db[e]);
        for (int b = 0; b < 4; b++)
            s->comp_gain[e][b] = 1;
    }
    for (int b = 0; b < 4; b++) {
        s->threshold_db[b] = -30;
        s->ratio[b] = 2;
    }
    return 0;
}
double fit_response_db(const Fit *s, int e, double hz) {
    if (e < 0 || e > 1 || !isfinite(hz))
        return NAN;
    double re = 0, im = 0;
    for (int i = 0; i < FIT_TAPS; i++) {
        re += s->taps[e][i] * cos(2 * ES_PI * hz * i / ES_RATE);
        im -= s->taps[e][i] * sin(2 * ES_PI * hz * i / ES_RATE);
    }
    return es_db(hypot(re, im));
}
/* Optional 16 kHz reference path. Algorithms adapted from PyClarity 0.9.0
 * fir2, Crossover and QMUL Compressor under MIT (LICENSE-clarity.txt).
 * Precompute the FIR off the audio thread. Only the IIR and envelope states
 * are added to the normal streaming convolution during playback. */
#include "reference_filters.h"
void fit_reference_design(const double *hl, double *taps) {
    double g[6], gain[FIT_TAPS], spec[513];
    fit_nalr_gains(hl,g);
    for (int i=0;i<FIT_TAPS;i++) {
        double f=8000.0*i/(FIT_TAPS-1), db=g[5];
        if (f<=bands[0]) db=g[0];
        else for (int j=1;j<6;j++) if (f<=bands[j]) {
            double t=(f-bands[j-1])/(bands[j]-bands[j-1]);
            db=(1-t)*g[j-1]+t*g[j];
            break;
        }
        gain[i]=es_gain(db);
    }
    int first=0;
    for (int j=1;j<FIT_TAPS;j++) {
        int last=(int)((double)j/(FIT_TAPS-1)*513)-1;
        for (int k=first;k<=last;k++) {
            double u=last==first?0:(double)(k-first)/(last-first);
            spec[k]=(1-u)*gain[j-1]+u*gain[j];
        }
        first=last+1;
    }
    for (int i=0;i<FIT_TAPS;i++) {
        double sum=0;
        for (int k=0;k<=512;k++)
            sum+=spec[k]*cos(ES_PI*k*(i-110)/512)*(k==0||k==512?.5:1);
        taps[i]=sum/512*(.54-.46*cos(2*ES_PI*i/220));
    }
}
static double filter_stage(double *z,int id,double x) {
    const double *a=sections[id].a,*b=sections[id].b;
    int n=sections[id].order;
    double y=b[0]*x+z[0];
    for (int i=1;i<n;i++) z[i-1]=b[i]*x-a[i]*y+z[i];
    z[n-1]=b[n]*x-a[n]*y;
    return y;
}
static double reference_compress(Fit *s,int ear,double x) {
    /* LP followed by preceding high passes and phase compensation. */
    const int path[4][3]={{0,6,7},{1,3,7},{2,3,4},{3,4,5}};
    double total=0;
    for (int band=0;band<4;band++) {
        double v=x;
        for (int j=0;j<3;j++)
            v=filter_stage(s->ref_state[ear][band][j],path[band][j],v);
        double db=20*log10(fmax(1e-6,fabs(v)));
        double request=.5*fmax(0,db+30);
        double *reduction=&s->ref_db[ear][band];
        double alpha=request>*reduction?exp(-1.0/160):exp(-1.0/1600);
        *reduction=alpha*(*reduction)+(1-alpha)*request;
        total+=v*es_gain(-*reduction);
    }
    return total;
}
void fit_process(Fit *s, const float *in, float *out) {
    int bad = 0;
    for (int i = 0; i < ES_SAMPLES; i++)
        bad |= !isfinite(in[i]);
    if (bad) {
        s->faults++;
        memset(out, 0, ES_SAMPLES * sizeof(float));
        memset(s->history, 0, sizeof(s->history));
        memset(s->low, 0, sizeof(s->low));
        memset(s->ref_state,0,sizeof(s->ref_state));
        memset(s->ref_db,0,sizeof(s->ref_db));
        return;
    }
    double split[2][4][ES_FRAMES], energy[2][4] = {{0}};
    const double cut[3] = {500, 1500, 4000};
    double coeff[3];
    for (int k = 0; k < 3; k++)
        coeff[k] = 1 - exp(-2 * ES_PI * cut[k] / ES_RATE);
    /* Lay out one continuous history per ear. Each tap updates 96
     * independent sums in time order, avoiding 42,432 circular indices
     * per block. Tap order is unchanged. Keep envelopes warm in bypass
     * so a mid-stream fitting change has the same initial conditions. */
    double filtered[2][ES_FRAMES]={{0}};
    for (int e=0; e<2; ++e) {
        double history[FIT_TAPS-1+ES_FRAMES];
        unsigned at=(s->pos+1)%FIT_TAPS;
        unsigned first=FIT_TAPS-1-s->pos;
        memcpy(history,s->history[e]+at,first*sizeof(double));
        memcpy(history+first,s->history[e],s->pos*sizeof(double));
        for (int i=0; i<ES_FRAMES; ++i) {
            double sample=in[2*i+e];
            history[FIT_TAPS-1+i]=sample;
            s->history[e][(s->pos+i)%FIT_TAPS]=sample;
        }
        for (int k=0; k<FIT_TAPS; ++k) {
            const double *src=history+FIT_TAPS-1-k;
            double tap=s->taps[e][k];
            for (int i=0; i<ES_FRAMES; ++i)
                filtered[e][i]+=tap*src[i];
        }
    }
    s->pos=(s->pos+ES_FRAMES)%FIT_TAPS;
    for (int i = 0; i < ES_FRAMES; i++) {
        for (int e = 0; e < 2; e++) {
            double x = filtered[e][i];
            if (s->reference && !s->bypass) {
                out[2*i+e]=(float)reference_compress(s,e,x);
                continue;
            }
            for (int k = 0; k < 3; k++)
                s->low[e][k] += coeff[k] * (x - s->low[e][k]);
            double v[4] = {s->low[e][0], s->low[e][1] - s->low[e][0], s->low[e][2] - s->low[e][1],
                           x - s->low[e][2]};
            for (int k = 0; k < 4; k++) {
                split[e][k][i] = v[k];
                energy[e][k] += v[k] * v[k];
            }
        }
    }
    if (s->reference && !s->bypass) return;
    double gains[2][4];
    for (int e = 0; e < 2; e++)
        for (int k = 0; k < 4; k++) {
            double p = energy[e][k] / ES_FRAMES, c = exp(-.006 / (p > s->power[e][k] ? .01 : .1));
            s->power[e][k] = c * s->power[e][k] + (1 - c) * p;
            double level = 10 * log10(fmax(s->power[e][k], 1e-30)),
                   ratio = es_clamp(es_finite(s->ratio[k]), 1, 20),
                   threshold = es_clamp(es_finite(s->threshold_db[k]), -120, 0);
            gains[e][k] =
                s->compressor ? es_gain(-fmax(0, level - threshold) * (1 - 1 / ratio)) : 1;
        }
    for (int i = 0; i < ES_FRAMES; i++)
        for (int e = 0; e < 2; e++) {
            double x = 0, t = (i + 1.0) / ES_FRAMES;
            for (int k = 0; k < 4; k++)
                x += split[e][k][i] * (s->comp_gain[e][k] + t * (gains[e][k] - s->comp_gain[e][k]));
            out[2 * i + e] = s->bypass ? in[2 * i + e] : (float)x;
        }
    memcpy(s->comp_gain, gains, sizeof(gains));
}
