#include "earshot.h"
#include <stdint.h>
#include <string.h>
#include <math.h>

#if defined(__aarch64__) && !defined(EAR_NO_NEON)
#include <arm_neon.h>
#define EAR_NEON 1
#elif defined(__wasm_simd128__)
#include <wasm_simd128.h>
#endif
enum {F=129,H=64,LMAX=6,CMAX=32};
typedef struct {const float *wi,*wh,*bi,*bh;} Rnn;
typedef struct {const float *nw,*nb,*iw,*ib,*ow,*ob,*cw,*cb,*dw,*db; Rnn fw,bw,inter; const float *lnw,*lnb,*ilw,*ilb; float a[CMAX],b[CMAX];} Block;
struct EarModel {int c,k,l; size_t ns; const unsigned char *blob; size_t bytes; uint32_t nt,payload,nf; const float *conv,*convb,*lnw,*lnb,*deconv,*deconvb,*dr,*di,*ir,*ii,*win; Block blocks[LMAX];
#ifdef EAR_FAST_NEON
 float recurrence[LMAX][2][4*H*H];
#endif
};
#ifdef EAR_FAST_NEON
#if !defined(EAR_NEON)
#error EAR_FAST_NEON requires AArch64
#endif
static void pack_weights(float *tiles, const float *source);
#endif
typedef struct {float frame[512],feat[4*F],x[F*CMAX],norm[F*CMAX],tmp[F*CMAX],rnn[F*2*H],proj[F*CMAX],z[2*F],wave[160];} Work;
static uint32_t u32(const unsigned char *p){uint32_t x;memcpy(&x,p,4);return x;}
static uint64_t u64(const unsigned char *p){uint64_t x;memcpy(&x,p,8);return x;}
static uint64_t expected_count(const EarModel*m,const char*n){
 if(!strcmp(n,"dft_r")||!strcmp(n,"dft_i")||!strcmp(n,"idft_r")||!strcmp(n,"idft_i"))return 256*F;
 if(!strcmp(n,"window"))return 160;
 if(!strcmp(n,"tfgridnet.conv.weight"))return m->c*4*9;
 if(!strcmp(n,"tfgridnet.deconv.weight"))return m->c*2*9;
 if(!strcmp(n,"tfgridnet.deconv.bias"))return 2;
 if(strstr(n,"weight_ih_l0"))return 4*H*m->c;
 if(strstr(n,"weight_hh_l0"))return 4*H*H;
 if(strstr(n,"bias_ih_l0")||strstr(n,"bias_hh_l0"))return 4*H;
 if(strstr(n,".intra_linear.weight"))return 2*H*m->c;
 if(strstr(n,".inter_linear.weight"))return H*m->c;
 if(strstr(n,".freq_compress.weight")||strstr(n,".freq_decompress.weight"))return m->c*m->c*m->k;
 if(strstr(n,"film_layer_")&&strstr(n,".weight"))return m->c*20;
 return m->c; /* remaining tensors are channel-wise LN/linear/conv biases */
}
static const float *find(const EarModel*m,const char*n){
 for(uint32_t j=0;j<m->nt;j++){const unsigned char *r=m->blob+64+160*j;
  if(!strncmp((const char*)r,n,112)){uint64_t o=u64(r+136),c=u64(r+144);if(o>m->nf || c>m->nf-o || c!=expected_count(m,n))return NULL;return (const float*)(m->blob+m->payload)+o;}}
 return NULL;
}
/* Tensor names have fixed suffixes and six single-digit layer indices.
 * Keep initialization available in a freestanding WASM worker without stdio. */
static const float *get(EarModel *m,const char *prefix,const char *suffix) {
 char key[112];
 size_t n=strlen(prefix), k=strlen(suffix);
 if(n+k>=sizeof(key))return NULL;
 memcpy(key,prefix,n);
 memcpy(key+n,suffix,k+1);
 return find(m,key);
}
static int rnn_init(EarModel*m,Rnn*r,const char*pre,int rev){
 r->wi=get(m,pre,rev?".weight_ih_l0_reverse.T":".weight_ih_l0.T");
 r->wh=get(m,pre,rev?".weight_hh_l0_reverse.T":".weight_hh_l0.T");
 r->bi=get(m,pre,rev?".bias_ih_l0_reverse":".bias_ih_l0");
 r->bh=get(m,pre,rev?".bias_hh_l0_reverse":".bias_hh_l0");
 return r->wi&&r->wh&&r->bi&&r->bh;
}
size_t ear_model_bytes(void){return sizeof(EarModel);}
int ear_init(void*mem,size_t n,const void*blob,size_t bytes){
 uint32_t one=1;if(*(unsigned char*)&one!=1 || sizeof(float)!=4 || !mem || n<sizeof(EarModel) || !blob || ((uintptr_t)blob&3) || bytes<64)return -1;
 EarModel*m=mem;memset(m,0,sizeof(*m));m->blob=blob;m->bytes=bytes;const unsigned char*p=blob;
 if(memcmp(p,"EARC11\0\0",8)||u32(p+8)!=1)return -2;
 m->c=u32(p+12);m->l=u32(p+20);m->k=u32(p+24);m->nt=u32(p+32);m->nf=u32(p+36);m->payload=u32(p+40);m->ns=u32(p+44);
 if(u32(p+16)!=H || u32(p+28)!=F || m->l!=6 || !((m->c==32&&m->k==1)||(m->c==16&&m->k==5)) || m->nt>512 || m->payload!=64+160*m->nt || m->payload>bytes || (size_t)m->nf*4!=bytes-m->payload || m->ns!=(size_t)(320+4*2*F+m->c*2*F+6*2*F*H+320))return -3;
 /* Validate every descriptor, including dimensions and byte ranges, before use. */
 for(uint32_t j=0;j<m->nt;j++){const unsigned char*r=p+64+160*j;uint32_t rank=u32(r+112);uint64_t cnt=1;if(!memchr(r,0,112)||rank>5)return -4;for(uint32_t i=0;i<rank;i++){uint32_t d=u32(r+116+4*i);if(!d||d>m->nf/cnt)return -4;cnt*=d;}if(cnt!=u64(r+144)||u64(r+136)>m->nf||cnt>m->nf-u64(r+136))return -4;}
#define LOAD(field,name) do{m->field=find(m,name);if(!m->field)return -5;}while(0)
 LOAD(conv,"tfgridnet.conv.weight");LOAD(convb,"tfgridnet.conv.bias");LOAD(lnw,"tfgridnet.ln.weight");LOAD(lnb,"tfgridnet.ln.bias");LOAD(deconv,"tfgridnet.deconv.weight");LOAD(deconvb,"tfgridnet.deconv.bias");LOAD(dr,"dft_r");LOAD(di,"dft_i");LOAD(ir,"idft_r");LOAD(ii,"idft_i");LOAD(win,"window");
 for(int j=0;j<m->l;j++){Block*b=&m->blocks[j];char pre[]="tfgridnet.blocks.0";
 pre[sizeof(pre)-2]=(char)('0'+j);
#define BLOAD(field,suffix) do{b->field=get(m,pre,suffix);if(!b->field)return -6;}while(0)
 BLOAD(nw,".intra_norm.weight");BLOAD(nb,".intra_norm.bias");BLOAD(iw,".intra_linear.weight.T");BLOAD(ib,".intra_linear.bias");BLOAD(lnw,".inter_norm.weight");BLOAD(lnb,".inter_norm.bias");BLOAD(ilw,".inter_linear.weight.T");BLOAD(ilb,".inter_linear.bias");
 if(m->k>1){BLOAD(cw,".freq_compress.weight");BLOAD(cb,".freq_compress.bias");BLOAD(dw,".freq_decompress.weight");BLOAD(db,".freq_decompress.bias");}
 char intra[]="tfgridnet.blocks.0.intra_seq2seq",inter[]="tfgridnet.blocks.0.inter_rnn";
 intra[sizeof(pre)-2]=inter[sizeof(pre)-2]=pre[sizeof(pre)-2];
 if(!rnn_init(m,&b->fw,intra,0)||!rnn_init(m,&b->bw,intra,1)||!rnn_init(m,&b->inter,inter,0))return -7;
#ifdef EAR_FAST_NEON
 pack_weights(m->recurrence[j][0],b->fw.wh);
 pack_weights(m->recurrence[j][1],b->bw.wh);
#endif
 if(j){char film[]="tfgridnet.film_layers.film_layer_0";
 film[sizeof(film)-2]=(char)('0'+j);
 const float*aw=get(m,film,".a.weight"),*ab=get(m,film,".a.bias"),*bw=get(m,film,".b.weight"),*bb=get(m,film,".b.bias");if(!aw||!ab||!bw||!bb)return -8;for(int c=0;c<m->c;c++){b->a[c]=aw[c*20+17]+ab[c];b->b[c]=bw[c*20+17]+bb[c];}}
 }
 return 0;
}
size_t ear_state_floats(const EarModel*m){return m->ns;}
size_t ear_workspace_bytes(const EarModel*m){(void)m;return sizeof(Work);}
void ear_reset(const EarModel*m,float*s){memset(s,0,m->ns*sizeof(float));}
/* Transposed matrix [input,output]. SIMD changes only arithmetic scheduling. */
static void mv(float*y,const float*x,const float*w,const float*b,int ni,int no){
 int o=0;
#ifdef EAR_NEON
 for(;o+16<=no;o+=16){float32x4_t a=vld1q_f32(b+o),d=vld1q_f32(b+o+4),e=vld1q_f32(b+o+8),f=vld1q_f32(b+o+12);
  for(int i=0;i<ni;i++){const float*p=w+i*no+o;float v=x[i];a=vmlaq_n_f32(a,vld1q_f32(p),v);d=vmlaq_n_f32(d,vld1q_f32(p+4),v);e=vmlaq_n_f32(e,vld1q_f32(p+8),v);f=vmlaq_n_f32(f,vld1q_f32(p+12),v);}
  vst1q_f32(y+o,a);vst1q_f32(y+o+4,d);vst1q_f32(y+o+8,e);vst1q_f32(y+o+12,f);}
#elif defined(__wasm_simd128__)
 for(;o+16<=no;o+=16){
  v128_t a=wasm_v128_load(b+o),d=wasm_v128_load(b+o+4);
  v128_t e=wasm_v128_load(b+o+8),f=wasm_v128_load(b+o+12);
  for(int i=0;i<ni;i++){
   const float*p=w+i*no+o;
   v128_t v=wasm_f32x4_splat(x[i]);
   a=wasm_f32x4_add(a,wasm_f32x4_mul(v,wasm_v128_load(p)));
   d=wasm_f32x4_add(d,wasm_f32x4_mul(v,wasm_v128_load(p+4)));
   e=wasm_f32x4_add(e,wasm_f32x4_mul(v,wasm_v128_load(p+8)));
   f=wasm_f32x4_add(f,wasm_f32x4_mul(v,wasm_v128_load(p+12)));
  }
  wasm_v128_store(y+o,a); wasm_v128_store(y+o+4,d);
  wasm_v128_store(y+o+8,e); wasm_v128_store(y+o+12,f);
 }
#endif
 for(;o<no;o++){float v=b[o];for(int i=0;i<ni;i++)v+=x[i]*w[i*no+o];y[o]=v;}
}
static void ln(float*y,const float*x,const float*w,const float*b,int n){
 float mean=0,var=0;for(int i=0;i<n;i++)mean+=x[i];mean/=n;for(int i=0;i<n;i++){float d=x[i]-mean;var+=d*d;}float inv=1.f/sqrtf(var/n+1e-5f);for(int i=0;i<n;i++)y[i]=(x[i]-mean)*inv*w[i]+b[i];
}
#if defined(__wasm_simd128__) && !defined(EAR_SCALAR_ACTIVATIONS)
#include "wasm_cells.h"
#elif defined(EAR_FAST_NEON)
#include "native_cells.h"
#endif
#ifdef EARSHOT_WASM_CELLS_H
// The temporal LSTMs have independent state for each frequency bin. Reuse
// each matrix load across four of them without changing the sum order.
static void mv_four(float*y,const float*x,const float*w,const float*b,int ni,int no){
 for(int o=0;o<no;o+=16) {
  v128_t accum[4][4];
  for(int k=0;k<4;k++)
   for(int col=0;col<4;col++)accum[k][col]=wasm_v128_load(b+o+4*col);
  for(int i=0;i<ni;i++) {
   v128_t weight[4];
   for(int col=0;col<4;col++)weight[col]=wasm_v128_load(w+i*no+o+4*col);
   for(int k=0;k<4;k++) {
    v128_t v=wasm_f32x4_splat(x[k*ni+i]);
    for(int col=0;col<4;col++)
     accum[k][col]=wasm_f32x4_add(accum[k][col],wasm_f32x4_mul(v,weight[col]));
   }
  }
  for(int k=0;k<4;k++)
   for(int col=0;col<4;col++)wasm_v128_store(y+k*no+o+4*col,accum[k][col]);
 }
}
static void four_cells(const Rnn*r,const float*x,float*h,float*c,int channels) {
 float a[4][4*H],b[4][4*H];
 mv_four(&a[0][0],x,r->wi,r->bi,channels,4*H);
 mv_four(&b[0][0],h,r->wh,r->bh,H,4*H);
 for(int i=0;i<4;i++)update_cell(a[i],b[i],h+i*H,c+i*H);
}
#endif
static void cell(const Rnn*r,const float*x,float*h,float*c,int ni){
 float a[4*H],b[4*H];mv(a,x,r->wi,r->bi,ni,4*H);mv(b,h,r->wh,r->bh,H,4*H);
#if defined(EARSHOT_WASM_CELLS_H) || defined(EAR_FAST_NEON)
 update_cell(a,b,h,c);
#else
 for(int i=0;i<H;i++){float ig=1.f/(1.f+expf(-(a[i]+b[i]))),fg=1.f/(1.f+expf(-(a[H+i]+b[H+i]))),g=tanhf(a[2*H+i]+b[2*H+i]),og=1.f/(1.f+expf(-(a[3*H+i]+b[3*H+i])));c[i]=fg*c[i]+ig*g;h[i]=og*tanhf(c[i]);}
#endif
}
int ear_step(const EarModel*m,const float in[192],const float*si,float out[96],float*so,void*workspace){
 if(!m||!in||!si||!out||!so||!workspace)return -1;
 Work*w=workspace;const int C=m->c,K=m->k,Q=F/K;
 if(si!=so)memcpy(so,si,m->ns*4);
 for(int ch=0;ch<2;ch++){memcpy(w->frame+ch*256,si+ch*160,160*4);memcpy(w->frame+ch*256+160,in+ch*96,96*4);}
 for(int ch=0;ch<2;ch++)memcpy(so+ch*160,w->frame+ch*256+96,160*4);
 /* Matrices serialized from common.py, no trigonometry in the real-time path. */
#ifdef EAR_FAST_NEON
 for(int ch=0;ch<2;ch++){
  fourier(w->feat+ch*F,w->frame+ch*256,m->dr,256,F,F);
  fourier(w->feat+(ch+2)*F,w->frame+ch*256,m->di,256,F,F);
 }
#else
 for(int ch=0;ch<2;ch++)for(int f=0;f<F;f++){float re=0,im=0;for(int n=0;n<256;n++){float v=w->frame[ch*256+n];re+=v*m->dr[n*F+f];im+=v*m->di[n*F+f];}w->feat[ch*F+f]=re;w->feat[(ch+2)*F+f]=im;}
#endif
 float*conv=so+320;float*dec=conv+4*2*F;float*states=dec+C*2*F;
 for(int f=0;f<F;f++)for(int c=0;c<C;c++){float v=m->convb[c];for(int i=0;i<4;i++)for(int t=0;t<3;t++)for(int k=0;k<3;k++){int q=f+k-1;if(q>=0&&q<F){float z=t==2?w->feat[i*F+q]:conv[(i*2+t)*F+q];v+=z*m->conv[((c*4+i)*3+t)*3+k];}}w->tmp[f*C+c]=v;}
 for(int i=0;i<4;i++){memmove(conv+i*2*F,conv+(i*2+1)*F,F*4);memcpy(conv+(i*2+1)*F,w->feat+i*F,F*4);}
 for(int f=0;f<F;f++)ln(w->x+f*C,w->tmp+f*C,m->lnw,m->lnb,C);
 for(int j=0;j<6;j++){const Block*b=&m->blocks[j];
  if(j)for(int f=0;f<F;f++)for(int c=0;c<C;c++)w->x[f*C+c]=w->x[f*C+c]*b->a[c]+b->b[c];
  if(K>1){for(int q=0;q<Q;q++)for(int o=0;o<C;o++){float v=b->cb[o];for(int i=0;i<C;i++)for(int k=0;k<K;k++)v+=w->x[(q*K+k)*C+i]*b->cw[(o*C+i)*K+k];w->tmp[q*C+o]=fmaxf(0,v);}for(int q=0;q<Q;q++)ln(w->norm+q*C,w->tmp+q*C,b->nw,b->nb,C);}
  else for(int q=0;q<Q;q++)ln(w->norm+q*C,w->x+q*C,b->nw,b->nb,C);
#ifdef EAR_FAST_NEON
  frequency(&b->fw,m->recurrence[j][0],w->norm,w->rnn,C,Q,0);
  frequency(&b->bw,m->recurrence[j][1],w->norm,w->rnn+H,C,Q,1);
  rows(w->proj,w->rnn,b->iw,b->ib,2*H,C,Q);
#else
  float h[H]={0},c[H]={0};for(int q=0;q<Q;q++){cell(&b->fw,w->norm+q*C,h,c,C);memcpy(w->rnn+q*2*H,h,H*4);}
  memset(h,0,sizeof(h));memset(c,0,sizeof(c));for(int q=Q-1;q>=0;q--){cell(&b->bw,w->norm+q*C,h,c,C);memcpy(w->rnn+q*2*H+H,h,H*4);}
  for(int q=0;q<Q;q++)mv(w->proj+q*C,w->rnn+q*2*H,b->iw,b->ib,2*H,C);
#endif
  if(K>1){for(int f=0;f<F;f++)for(int o=0;o<C;o++){float v=b->db[o];if(f<Q*K)for(int i=0;i<C;i++)v+=w->proj[(f/K)*C+i]*b->dw[(i*C+o)*K+f%K];w->x[f*C+o]+=v;}}
  else for(int i=0;i<F*C;i++)w->x[i]+=w->proj[i];
  for(int f=0;f<F;f++)ln(w->norm+f*C,w->x+f*C,b->lnw,b->lnb,C);
  float*cs=states+j*2*F*H,*hs=cs+F*H;
  int f=0;
#if defined(EARSHOT_WASM_CELLS_H) || defined(EAR_FAST_NEON)
  for(;f+4<=F;f+=4) {
   four_cells(&b->inter,w->norm+f*C,hs+f*H,cs+f*H,C);
   mv_four(w->tmp+f*C,hs+f*H,b->ilw,b->ilb,H,C);
  }
#endif
  for(;f<F;f++){cell(&b->inter,w->norm+f*C,hs+f*H,cs+f*H,C);mv(w->tmp+f*C,hs+f*H,b->ilw,b->ilb,H,C);}
  for(int i=0;i<F*C;i++)w->x[i]+=w->tmp[i];
 }
 /* ConvTranspose2d: time input index t contributes kernel time 2-t. */
 for(int o=0;o<2;o++)for(int f=0;f<F;f++){float v=m->deconvb[o];for(int c=0;c<C;c++)for(int t=0;t<3;t++)for(int k=0;k<3;k++){int q=f+1-k;if(q>=0&&q<F){float z=t==2?w->x[q*C+c]:dec[(c*2+t)*F+q];v+=z*m->deconv[((c*2+o)*3+2-t)*3+k];}}w->z[o*F+f]=v;}
 for(int c=0;c<C;c++){memmove(dec+c*2*F,dec+(c*2+1)*F,F*4);for(int f=0;f<F;f++)dec[(c*2+1)*F+f]=w->x[f*C+c];}
 float*ist=states+6*2*F*H;
#ifdef EAR_FAST_NEON
 fourier(w->wave,w->z,m->ir+96,F,160,256);
 fourier(w->tmp,w->z+F,m->ii+96,F,160,256);
 for(int n=0;n<160;n++)w->wave[n]=(w->wave[n]+w->tmp[n])*m->win[n];
#else
 for(int n=0;n<160;n++){float re=0,im=0;for(int f=0;f<F;f++){re+=w->z[f]*m->ir[f*256+n+96];im+=w->z[F+f]*m->ii[f*256+n+96];}w->wave[n]=(re+im)*m->win[n];}
#endif
 for(int n=0;n<96;n++)out[n]=w->wave[n]+(n<64?ist[(n+96)*2+1]:0);
 for(int n=0;n<160;n++){ist[n*2]=ist[n*2+1];ist[n*2+1]=w->wave[n];}
 return 0;
}
