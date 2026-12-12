"""Earshot's typography, waveform and editorial graphics at delivery resolution."""
from functools import lru_cache
from math import cos, sin, pi, sqrt
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from script import W,H

PAPER='#f7f5ee'
INK='#132834'
BLUE='#1747ce'
LINE='#c9cec7'
MUTED='#52636a'
DEEP='#0b202d'
MINT='#baffde'
ORANGE='#ff9463'
POWDER='#9bc4ff'
MILK='#fffef9'
BRICK='#a63b1b'
SLATE='#8dabba'
SKY='#dbeaff'
SEA='#1c6f64'
TYPES={
    'book':'Supplemental/Georgia.ttf',
    'it':'Supplemental/Georgia Italic.ttf',
    'bold':'Supplemental/Arial Bold.ttf',
    'sans':'Supplemental/Arial.ttf',
    'code':'Menlo.ttc',
    'mono':'Menlo.ttc',
}


def crop(t):
    return max(0,min(1,t))


def smooth(t):
    r=crop(t)
    return r*r*(3-2*r)


def ease(t):
    return 1-(1-crop(t))**4


def blend(a,b,t):
    t=crop(t)
    return '#'+''.join(f'{round(int(a[n:n+2],16)*(1-t)+int(b[n:n+2],16)*t):02x}' for n in (1,3,5))


@lru_cache(maxsize=300)
def font(size,face):
    path=Path('/System/Library/Fonts')/TYPES[face]
    return ImageFont.truetype(str(path),round(size),index=1 if face=='mono' else 0)


@lru_cache(maxsize=4096)
def advance(s,size,face):
    return font(size,face).getlength(s)


@lru_cache(maxsize=740)
def ink_mask(s,size,face):
    f=font(size,face)
    box=f.getbbox(s,anchor='ls')
    m=Image.new('L',(box[2]-box[0]+4,box[3]-box[1]+4))
    ImageDraw.Draw(m).text((2-box[0],2-box[1]),s,font=f,anchor='ls',fill=255)
    return m,box[0]-2,box[1]-2


def round_box(x0,y0,x1,y1):
    return tuple(round(a) for a in (x0,y0,x1,y1))


def fit(s,size,face,room):
    if room and advance(s,size,face)>room:
        size=int(size*room/advance(s,size,face))
        while advance(s,size,face)>room:
            size-=1
    return size


class Paper:
    def __init__(self,bg=PAPER):
        self.bg=bg
        self.dark=bg in (INK,BLUE,DEEP)
        self.fg=PAPER if self.dark else INK
        self.muted=(SKY if bg==BLUE else '#b7cbd1') if self.dark else MUTED
        self.rule=('#6387da' if bg==BLUE else '#466270') if self.dark else LINE
        self.accent=MINT if self.dark else BLUE
        self.warn=ORANGE if self.dark else BRICK
        self.img=Image.new('RGB',(W,H),bg)
        self.d=ImageDraw.Draw(self.img)
        self.boxes=[]

    def type(self,x,y,s,z,face='book',c=None,align='l',maxw=None):
        if not s:
            return x
        s=str(s)
        if s.isspace():
            return x+advance(s,z,face)
        z=fit(s,z,face,maxw)
        width=advance(s,z,face)
        x-={'l':0,'c':.5,'r':1}[align]*width
        m,dx,dy=ink_mask(s,z,face)
        # Rounding the far edge separately changes an odd mask width at .5 px.
        left,top=round(x+dx),round(y+dy)
        b=(left,top,left+m.width,top+m.height)
        assert b[0]>=27 and b[2]<=W-27 and b[1]>=10 and b[3]<=H-10,(b,s)
        self.img.paste(c or self.fg,b,m)
        self.boxes.append((s,b,z))
        return x+width

    def ruleline(self,x1,y1,x2,y2,c=None,w=2):
        self.d.line(round_box(x1,y1,x2,y2),c or self.rule,max(round(w),1))

    def rect(self,x,y,w,h,c,r=0):
        if w<.75 or h<.75:
            return
        self.d.rounded_rectangle(round_box(x,y,x+w-1,y+h-1),min(round(r),round(h/2),round(w/2)),fill=c)

    def dot(self,x,y,r,fill,border=None,sw=1):
        self.d.ellipse(round_box(x-r,y-r,x+r,y+r),fill=fill,outline=border,width=round(sw))

    def arc(self,x,y,r,a,b,col,w=3):
        self.d.arc(round_box(x-r,y-r,x+r,y+r),a,b,col,width=w)

    def logo(self,x,y,sz,c):
        step=sz*.215
        for i,f in enumerate([.24,.60,1,.50,.24]):
            h=f*sz*.91
            self.rect(x+i*step,y-h/2,.122*sz,h,c,sz/16)

    def header(self,label,no,extra=''):
        self.logo(101,80,51,self.accent)
        self.type(168,98,'Earshot',51,'bold')
        self.ruleline(390,58,390,103,self.rule,2)
        self.type(426,94,label,32,'bold',self.fg,maxw=715)
        if extra:
            self.type(1652,93,extra,26,'code',self.muted,'r',484)
        self.type(1818,93,no,28,'mono',self.accent,'r')
        self.ruleline(103,143,1817,143)

    def caption(self,s):
        if not s:
            return
        room=1660
        z=43
        lines=[s]
        if advance(s,z,'bold')>room:
            tokens=s.split()
            splits=[(' '.join(tokens[:i]),' '.join(tokens[i:])) for i in range(2,len(tokens)-1)]
            left,right=min(splits,key=lambda ab:max(advance(x,z,'bold') for x in ab))
            lines=[left,right]
        for i,line in enumerate(lines):
            size=fit(line,z,'bold',room)
            assert size>=38,(size,line)
            width=advance(line,size,'bold')+58
            base=(977 if len(lines)==1 else 944)+61*i
            self.rect((W-width)/2,base-46,width,64,'#061722',9)
            self.type(W/2,base,line,size,'bold',MILK,'c')

    def wave(self,x,y,w,h,bins,t,active=None,upcoming=None,progress=True):
        active=active or self.accent
        upcoming=upcoming or self.rule
        step=w/len(bins)
        for i,v in enumerate(bins):
            band=max(5,h*v)
            c=active if (i+.5)/len(bins)<=t else upcoming
            self.rect(x+step*(i+.18),y-band/2,step*.65,band,c,step*.35)
        if progress:
            pos=x+crop(t)*w
            self.ruleline(pos,y-h*.52,pos,y+h*.52,self.fg,4)
            self.dot(pos,y-h*.52,7,self.fg)

    def badge(self,x,y,text,bg=None,fg=None,size=27):
        bg=bg or self.accent
        fg=fg or (INK if self.dark else PAPER)
        width=advance(text,size,'mono')+53
        self.rect(x,y-39,width,58,bg,29)
        self.type(x+26,y,text,size,'mono',fg)
        return x+width

    def ear(self,x,y,r,angle,highlight=None):
        # Plan view of a head, the two ears and a triangular nose.
        a=angle*pi/180
        def p(u,v):
            return (x+r*(u*cos(a)-v*sin(a)),y+r*(u*sin(a)+v*cos(a)))
        for direction in (-1,1):
            self.dot(*p(direction*.98,0),r*.23,self.fg)
        self.dot(x,y,r,self.fg)
        self.d.polygon([p(-.33,-.91),p(.33,-.91),p(0,-1.38)],fill=self.fg)
        self.dot(x,y,r*.75,self.bg)
        if highlight:
            self.arc(x,y,r*.52,216+angle,324+angle,highlight,10)

    def caption_for(self,beat,t):
        for lo,hi,s in beat['caps']:
            if lo-.018<=t<hi+.044:
                self.caption(s)
                return

    def tag(self,x,y,s,w=1000,c=None):
        self.type(x,y,s.upper(),29,'mono',c or self.accent,maxw=w)

    def body(self,x,y,s,z=37,w=1530,face='sans',c=None):
        self.type(x,y,s,z,face,c or self.muted,maxw=w)

    def icon_headphones(self,x,y,r,col):
        self.arc(x,y,r,180,360,col,round(.18*r))
        for xx in (x-r*.9,x+r*.54):
            self.rect(xx,y-5,r*.38,r*.69,col,r*.16)


def stereo_point(cx,cy,r,deg):
    a=deg*pi/180
    return cx+sin(a)*r,cy-cos(a)*r
