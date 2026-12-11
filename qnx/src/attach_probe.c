#define _QNX_SOURCE 1
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <secpol/secpol.h>
#include <dlfcn.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
int secpol_resmgr_attach(secpol_file_t *h,dispatch_t *d,resmgr_attr_t *a,const char *p,enum _file_type ft,unsigned flags,const resmgr_connect_funcs_t *cf,const resmgr_io_funcs_t *io,iofunc_attr_t *at,bool *set){
 int (*fn)(secpol_file_t *,dispatch_t *,resmgr_attr_t *,const char *,enum _file_type,unsigned,const resmgr_connect_funcs_t *,const resmgr_io_funcs_t *,iofunc_attr_t *,bool *)=dlsym(RTLD_NEXT,"secpol_resmgr_attach");
 fprintf(stderr,"ATTACH begin path=%s ftype=%d flags=%x\n",p,ft,flags);int rc=fn(h,d,a,p,ft,flags,cf,io,at,set);fprintf(stderr,"ATTACH rc=%d errno=%d (%s)\n",rc,errno,strerror(errno));return rc;
}
