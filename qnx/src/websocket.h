#ifndef ES_WEBSOCKET_H
#define ES_WEBSOCKET_H
#include <stdint.h>
#include <string.h>
/* RFC 6455 handshake: SHA-1 is mandated for the public nonce, not authentication. */
static uint32_t rol(uint32_t n,int b){return (n<<b)|(n>>(32-b));}
static void ws_accept(const char *key,char result[29]){
 unsigned char data[256]={0},hash[20];size_t n=strlen(key);memcpy(data,key,n);memcpy(data+n,"258EAFA5-E914-47DA-95CA-C5AB0DC85B11",36);n+=36;size_t blocks=(n+9+63)/64;data[n]=128;uint64_t bits=n*8;for(int i=0;i<8;i++)data[blocks*64-1-i]=(bits>>(i*8))&255;
 uint32_t h[5]={0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0};
 for(size_t b=0;b<blocks;b++){uint32_t w[80];for(int i=0;i<16;i++){unsigned char *p=data+b*64+i*4;w[i]=((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];}for(int i=16;i<80;i++)w[i]=rol(w[i-3]^w[i-8]^w[i-14]^w[i-16],1);uint32_t a=h[0],c=h[2],d=h[3],e=h[4],bb=h[1];for(int i=0;i<80;i++){uint32_t f,k;if(i<20){f=(bb&c)|((~bb)&d);k=0x5a827999;}else if(i<40){f=bb^c^d;k=0x6ed9eba1;}else if(i<60){f=(bb&c)|(bb&d)|(c&d);k=0x8f1bbcdc;}else{f=bb^c^d;k=0xca62c1d6;}uint32_t t=rol(a,5)+f+e+k+w[i];e=d;d=c;c=rol(bb,30);bb=a;a=t;}h[0]+=a;h[1]+=bb;h[2]+=c;h[3]+=d;h[4]+=e;}
 for(int i=0;i<20;i++)hash[i]=(h[i/4]>>(24-(i%4)*8))&255;
 const char *b64="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";int p=0;for(int i=0;i<20;i+=3){uint32_t v=(uint32_t)hash[i]<<16;if(i+1<20)v|=(uint32_t)hash[i+1]<<8;if(i+2<20)v|=hash[i+2];result[p++]=b64[v>>18];result[p++]=b64[(v>>12)&63];result[p++]=i+1<20?b64[(v>>6)&63]:'=';result[p++]=i+2<20?b64[v&63]:'=';}result[p]=0;
}
#endif
