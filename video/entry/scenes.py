"""Editorial scenes drawn from current Earshot evidence and unaltered guest captures."""
from bisect import bisect_right
from functools import lru_cache
import math

from PIL import Image

from paper import (BLUE, BRICK, DEEP, INK, MINT, MILK, MUTED, ORANGE, PAPER, POWDER, SKY,
                   Paper, advance, blend, crop, ease, fit, smooth, stereo_point)
from script import FPS, H, W, PHONE_INTERVALS


def held(rows,t,key):
    return rows[max(0,bisect_right([x[key] for x in rows],t)-1)]


@lru_cache(maxsize=4)
def getpng(path):
    with Image.open(path) as img:
        assert img.size==(780,1688)
        return img.convert('RGB')


def digits(v,suffix=''):
    v=round(v)
    return ('−'+str(abs(v)) if v<0 else ('+' if v>0 else '')+str(v))+suffix


class Stories:
    def __init__(self,data):
        self.data=data

    def page(self,key,frame):
        d=self.data
        b=d.beats[key]
        t=frame/FPS
        dur=b['frames']/FPS
        p=getattr(self,'draw_'+key)(t,dur)
        p.caption_for(b,t)
        return p

    def progress(self,key,t):
        return crop(t/self.data.timeline['items'][key+'.0']['seconds'])

    def draw_question(self,t,dur):
        p=Paper()
        p.header('The listening test','01 / 07','QNX 8.0')
        up=ease(t/.52)
        p.tag(106,251,'Kitchen   /   Simulated moderate hearing loss',1160)
        p.type(100,432+30*(1-up),'How soon can they',130,'book',maxw=1215)
        p.type(99,595+39*(1-up),'send for him?',152,'it',BLUE,maxw=1180)
        x,y=1537,462
        for j in range(3):
            r=213+46*j
            p.arc(x,y,r,-144,135,blend(PAPER,BLUE,.10+.07*j),3)
        p.dot(x,y,196,BLUE)
        phases=[.31,.60,1.,.60,.28]
        for j,f in enumerate(phases):
            a=f*(.64+.36*math.cos(4.5*t+j*.92)**2)
            h=232*a
            p.rect(x-115+j*50,y-h/2,30,h,MINT,15)
        p.icon_headphones(133,777,32,INK)
        p.type(200,786,'Headphones help. Start at low volume.',40,'bold')
        return p

    def compare(self,key,t):
        out=key=='after'
        u=self.progress(key,t)
        p=Paper(BLUE if out else INK)
        p.header('The listening test','01 / 07','KITCHEN   /   SAME INPUT')
        p.badge(104,264,'B' if out else 'A')
        p.type(210,278,'Earshot' if out else 'Room',85,'book')
        p.type(1815,269,'How soon can they send for him?',59,'it',p.fg,'r',1100)
        p.wave(108,542,1705,348,self.data.waves[key][180],u,active=MINT,
               upcoming='#7d9be5' if out else '#638391')
        p.body(106,819,'Simulated moderate loss   /   Matched loudness',36,1160,c=p.fg)
        duration=self.data.timeline['items'][key+'.0']['seconds']
        p.type(1811,819,'%.2f s'%min(t,duration),39,'mono',MINT,'r')
        return p

    def draw_before(self,t,dur):
        return self.compare('before',t)

    def draw_after(self,t,dur):
        return self.compare('after',t)

    def draw_again(self,t,dur):
        p=Paper(BLUE)
        p.header('The listening test','01 / 07','KITCHEN   /   REPLAY')
        p.type(101,393,'Same kitchen.',145,'book')
        p.type(97,577,'Same loudness.',158,'it',MINT)
        p.wave(109,772,1700,110,self.data.waves['before'][180],1-ease(t/(dur*.88)),
               active=MINT,upcoming='#82a1ef')
        return p

    def draw_answer(self,t,dur):
        p=Paper()
        p.header('The listening test','01 / 07','ANSWER')
        p.tag(107,266,'How soon can they send for him?',1400)
        a=ease(t/.6)
        p.type(97,527+32*(1-a),'In a minute.',205,'it',BLUE,maxw=1660)
        p.ruleline(109,612,108+1697*ease(t/1.22),612,BLUE,5)
        p.type(109,716,'“For if he’s anywhere on the farm,',61,'book',maxw=1690)
        p.type(108,795,'we can send for him in a minute.”',61,'book',maxw=1690)
        return p

    def phone_screen(self,p,t,dur,key):
        d=self.data
        # Screen and telemetry use the same source clock. Preserve the spoken
        # narration and record each visual replay speed in the edit log.
        start,end=PHONE_INTERVALS[key]
        sec=start+(end-start)*crop(t/dur)
        frame=held(d.frames,sec,'t')
        state=held(d.readings,frame['t'],'time')['state']
        picture=getpng(d.base/'phone'/frame['name'])
        # Crop around the actual controls. No DOM additions or hidden overlays.
        width=589
        ratio=width/780
        height=693
        # The room gain button is below the initial crop. Pan across the
        # actual screen to include both controls, then back to the presets.
        y0=round(536*(smooth((sec-3.22)/1.22)-smooth((sec-5.88)/1.14))) if key=='mix' else 0
        box=(0,y0,780,y0+round(height/ratio))
        left,top=1194,170
        screen=picture.crop(box).resize((width,height),Image.Resampling.LANCZOS)
        p.rect(left-13,top-12,width+26,height+22,'#091524',22)
        p.img.paste(screen,(left,top))
        for ev in d.phone['events']:
            lapse=sec-ev['tap']
            if 0<=lapse<.59:
                xx=left+ev['x']*ratio*2
                yy=top+(ev['y']*2-y0)*ratio
                if top+9<=yy<=top+height-9:
                    p.arc(xx,yy,24+18*ease(lapse/.59),0,360,ORANGE,6)
        return state,frame['t']

    def phone(self,t,dur,fit_tab):
        p=Paper(PAPER if not fit_tab else INK)
        p.header('The phone mixer','02 / 07','QNX WEB CONTROLLER')
        state,_=self.phone_screen(p,t,dur,'fit' if fit_tab else 'mix')
        if not fit_tab:
            p.type(101,317,'Voice up.',114,'book')
            p.type(100,446,'Room down.',124,'it',BLUE,maxw=998)
            for j,(name,v) in enumerate([('Voices',state['g_voice_db']),('Everything else',state['g_rest_db'])]):
                yy=560+119*j
                p.type(108,yy,name,38,'bold')
                p.type(1020,yy,digits(v,' dB') if v>-60 else 'Mute',40,'mono',BLUE,'r')
                p.rect(108,yy+26,913,13,'#d2dade',7)
                x=108+913*(v+60)/72
                p.rect(108,yy+26,x-108,13,BLUE,7)
                p.dot(x,yy+32.5,18,BLUE)
            p.body(107,828,'6 presets   /   20 sound estimates   /   stereo room',35,1000)
        else:
            label={'mild':'Mild','moderate':'Moderate','normal':'Normal','sloping':'Sloping'}[state['profile']]
            p.type(98,309,'Fit each ear.',113,'book',maxw=1040)
            p.type(101,454,label,119,'it',MINT,maxw=1100)
            p.ruleline(109,513,1016,513)
            for j,s in enumerate(('Six frequencies per ear','NAL-R gain targets','Four compression bands')):
                y=595+78*j
                p.dot(123,y-12,9,MINT)
                p.type(159,y,s,47,'sans',PAPER)
            p.body(107,831,'Uncalibrated research settings',34,962,c=p.muted)
        return p

    def draw_mix(self,t,dur):
        return self.phone(t,dur,False)

    def draw_fit(self,t,dur):
        return self.phone(t,dur,True)

    def draw_restart(self,t,dur):
        p=Paper(DEEP)
        p.header('Restart from the controller','04 / 07','QNX WEB CONTROLLER')
        state,sec=self.phone_screen(p,t,dur,'restart')
        event=self.data.restart
        arm,send=self.data.phone['events'][-2:]
        ready=state['ai_ready_pid']==state['ai_pid']==event['replacement']
        if ready:
            stage='Replacement ready'
            label='New process'
        elif sec>=send['tap']:
            stage='Stop requested'
            label='Restarting…'
        elif sec>=arm['tap']:
            stage='Armed'
            label='Main process'
        else:
            stage='Main running'
            label='Main process'
        p.badge(109,252,stage,MINT if ready or sec<arm['tap'] else ORANGE)
        p.type(103,402,label,92,'book',maxw=978)
        pid=str(event['replacement'] if ready else event['main'])
        p.type(100,539,pid,121,'mono',MINT if ready else PAPER,maxw=1000)
        p.ruleline(110,600,1090,600)
        p.type(109,681,'Backup process',40,'sans',p.muted)
        p.type(1080,681,str(state['small_pid']),48,'mono',PAPER,'r',553)
        p.type(109,789,'Source blocks since first tap',37,'sans',p.muted)
        at=held(self.data.readings,arm['tap'],'time')['state']['source_blocks']
        count=str(state['source_blocks']-at) if sec>=arm['tap'] else '—'
        p.type(1080,789,count,48,'mono',MINT,'r',313)
        return p

    def rotate(self,key,t,dur):
        d=self.data
        matched=key=='one'
        p=Paper(BLUE if matched else PAPER)
        p.header('Following one person','03 / 07','TWO SIMULATED VIEWS')
        cx,cy,r=1376,667,362
        u=smooth((t-dur*.34)/(dur*.47)) if key=='turn' else 1
        angle=d.pair['rotation']*u
        col=p.accent
        for radius in (184,275,r):
            p.arc(cx,cy,radius,-156,-23,p.rule,3)
        a,b=d.pair['angles']
        ax,ay=stereo_point(cx,cy,r,a-angle)
        bx,by=stereo_point(cx,cy,r,b-angle)
        for x,y,n,active in ((bx,by,'B',False),(ax,ay,'A',True)):
            clr=col if active else p.muted
            if matched and not active:
                clr='#82abef'
            p.ruleline(x,y,cx,cy,clr,7 if active else 3)
            p.dot(x,y,61,clr)
            p.type(x,y+24,n,68,'bold',p.bg,'c')
        p.ear(cx,cy,85,0,col)
        p.type(cx,832,f'{round(angle)}° turn',37,'mono',p.fg,'c')
        if key=='turn':
            p.tag(107,271,'The next conversation')
            p.type(100,414,'Two voices.',117,'book',maxw=854)
            p.type(98,561,'One turn.',129,'it',BLUE,maxw=851)
            p.body(109,703,'Start facing A. Turn toward B.',42,898)
            p.body(109,762,'Can you still pick out A?',42,898)
        else:
            p.tag(108,272,'02   /   QNX output' if matched else '01   /   Room recording')
            p.type(98,446,'Follow A.' if matched else 'Both voices.',108,'it' if matched else 'book',
                   p.accent if matched else INK,maxw=881)
            p.wave(109,636,795,211,d.waves[key][96],self.progress(key,t))
            p.body(109,827,'Same excerpt   /   Matched loudness',35,855,c=p.fg)
        return p

    def draw_turn(self,t,dur):
        return self.rotate('turn',t,dur)

    def draw_two(self,t,dur):
        return self.rotate('two',t,dur)

    def draw_one(self,t,dur):
        return self.rotate('one',t,dur)

    def draw_refuse(self,t,dur):
        p=Paper()
        p.header('Following one person','03 / 07','QNX   /   OFFLINE MATCHING')
        p.type(103,300,'When should it choose?',103,'book',maxw=1690)
        p.type(108,391,'160 conversations with A still speaking',46,'sans',MUTED)
        f=self.data.turn['summary']['follow']
        enter=ease(t/1.08)
        for j in range(f['n']):
            c=BLUE if j<f['helped'] else '#9bacae'
            xx=109+(j%40)*42.7
            yy=449+43*(j//40)
            p.rect(xx,yy,34,34,c if j<enter*f['n'] else p.rule,7)
        p.dot(129,681,15,BLUE)
        p.type(166,698,'104 useful matches',51,'bold')
        p.dot(1030,681,15,'#9bacae')
        p.type(1067,698,'56 declines',51,'bold')
        p.body(110,815,'When A left, it chose the wrong voice 2 times in 160.',42,1660,c=BRICK)
        return p

    def draw_guest(self,t,dur):
        p=Paper(DEEP)
        p.header('Who owns the next block?','04 / 07','QEMU VIRT   /   ARM64')
        shell=self.data.shell
        p.tag(108,212,'Recorded QNX shell output')
        p.type(109,286,shell[0]['command'],42,'mono',MINT)
        p.type(109,349,shell[0]['response'].strip(),40,'code',PAPER,maxw=1680)
        p.type(109,425,shell[1]['command'],33,'mono',MINT,maxw=1670)
        lines=shell[1]['response'].splitlines()
        # The screen is a literal excerpt. Preserve the numerical priorities
        # and the original order of every selected row.
        selected=[]
        names=set()
        for line in lines:
            token=next((key for key in ['pid tid','earshot-io','earshot-out','earshot-safety','earshot-ai-big','earshot-ai-sm'] if key in line),None)
            if token is not None and token not in names:
                names.add(token)
                selected.append(line.rstrip())
        assert 4<=len(selected)<=6 and 'earshot-safety' in names and 'earshot-out' in names
        for i,line in enumerate(selected):
            y=487+49*i
            focused=('earshot-out' in line or 'earshot-safety' in line)
            hue=MINT if focused and t>dur*.48 else PAPER
            p.type(107,y,line,34,'code',hue,maxw=1698)
        p.ruleline(109,773,1800,773)
        p.type(109,840,'FIFO 63  Monitor',34,'mono',MINT)
        p.type(716,840,'62  Output',34,'mono',MINT)
        p.type(1270,840,'20  Speech',34,'mono',PAPER)
        return p

    def draw_setup(self,t,dur):
        p=Paper(BLUE)
        p.header('Kill the main model','04 / 07','QPLMS   /   SIGKILL')
        p.type(105,326,'Will you hear a gap in',93,'book')
        p.type(84,626,'“sail”',297,'it',MINT)
        p.type(132+advance('“sail”',297,'it'),612,'?',221,'book',PAPER)
        p.body(108,826,'Recorded QNX output   /   Original sample order',39,1650,c=PAPER)
        return p

    def draw_crash(self,t,dur):
        d=self.data
        p=Paper(INK)
        p.header('Kill the main model','04 / 07','QNX RETURN   /   8.4 s')
        when=d.word['marker_s']
        u=self.progress('crash',t)
        # The recording concatenates real source blocks. Retain all the
        # off-target downshifts as well as the 24-block restart.
        i=min(len(d.blocks)-1,math.floor(t*16000/96+1e-9))
        lane=d.blocks[i]['lane']
        p.badge(107,245,{'BIG':'Main','SMALL':'Backup','RAW':'Room'}[lane],
            {'BIG':MINT,'SMALL':ORANGE,'RAW':SKY}[lane])
        p.type(1810,245,f'Block {i:04d}',32,'mono',p.muted,'r')
        groups=[(0,8),(8,16),(16,24),(24,30)]
        start,end=next(((a,b) for a,b in groups if t<d.words[b-1][2]+.16),groups[-1])
        phrase=d.words[start:end]
        words=[word for word,a,b in phrase]
        size=fit(' '.join(words),107,'book',1600)
        space=advance(' ',size,'book')
        x=(W-sum(advance(s,size,'book') for s in words)-space*(len(words)-1))/2
        for word,a,b in phrase:
            color=(ORANGE if word=='sail' else MINT) if t>=a else p.muted
            x=p.type(x,441,word,size,'book',color)+space
        w=1697
        x=109
        y=629
        p.wave(x,y,w,192,d.waves['crash'][180],u)
        hit=x+w*when/8.4
        p.ruleline(hit,492,hit,755,ORANGE,5)
        p.dot(hit,492,9,ORANGE)
        p.type(hit,805,'SIGKILL  3.974 s',34,'mono',ORANGE,'c')
        p.type(109,805,'0 s',30,'code',p.muted)
        p.type(1806,805,'8.4 s',30,'code',p.muted,'r')
        return p

    def draw_zoom(self,t,dur):
        d=self.data
        p=Paper()
        p.header('The handoff','04 / 07','BLOCKS   /   REAL TRACE')
        p.type(103,296,'144 ms on backup.',105,'book',maxw=1390)
        p.tag(105,374,'One bar per 6 ms of audio')
        first=657
        end=697
        step=1697/(end-first)
        x=lambda i:109+(i-first)*step
        for i in range(first,end):
            b=d.blocks[i]
            assert int(b['sequence'])==i
            h=41+292*math.sqrt(float(b['abs_peak']))
            col=BLUE if b['lane']=='BIG' else '#c24b1c'
            if i-first>ease(t/1.32)*(end-first):
                col=p.rule
            p.rect(x(i)+3,625-h,step-7,h,col,5)
        p.ruleline(109,643,1805,643)
        for order,(label,i,color) in enumerate([('663  Main',663,BLUE),('664–687  Backup',676,BRICK),('688  Main',688,BLUE)]):
            xc=x(i)+step/2
            p.ruleline(xc,643,xc,666,color,3)
            p.type(xc,721,label,36,'bold',color,'c')
        if t<dur*.52:
            p.body(109,829,'The last output using the main model finished 4.187 ms after the kill request.',37,1660)
        else:
            p.body(109,829,'First backup output +10.042 ms     /     Main restored +154.082 ms',37,1660)
        return p

    def draw_load(self,t,dur):
        p=Paper()
        p.header('The cost of falling back','04 / 07','1,400 BLOCKS PER RUN')
        p.type(102,286,'Same sentence. More load.',96,'book',maxw=1690)
        palette={'BIG':BLUE,'SMALL':'#d25a29','RAW':'#708a91'}
        for j,(lane,label) in enumerate([('BIG','Main'),('SMALL','Backup'),('RAW','Room')]):
            x=124+310*j
            p.dot(x,365,14,palette[lane])
            p.type(x+30,378,label,36,'bold')
        p.type(1805,379,'Speech SI-SNR',35,'sans',MUTED,'r')
        for j,row in enumerate(self.data.load):
            yy=471+j*120
            p.type(108,yy+46,['Quiet','Contended','Heavy'][j],43,'bold')
            offset=410
            for k in ('BIG','SMALL','RAW'):
                n=row['ladder'].get(k,0)
                w=1050*n/1400
                p.rect(offset,yy,w*ease((t-.10*j)/.75),62,palette[k],3)
                offset+=w
            p.type(1807,yy+50,'%.2f dB'%row['target_si_snr_db'],48,'mono',INK,'r')
        p.body(110,844,'Each bar shows how often the output process used each source.',34)
        return p

    def draw_stress(self,t,dur):
        p=Paper(INK)
        p.header('A hundred minutes under faults','05 / 07','QNX VM   /   DEDICATED RUN')
        v=self.data.primary
        p.tag(111,267,'1,000 kills    +    1,000 pauses')
        z=ease((t-.1)/1.36)
        p.type(87,459+16*(1-z),f"{v['blocks']:,}",198,'book',MINT,maxw=1285)
        p.type(113,575,'audio blocks returned in order',51,'bold')
        p.ruleline(110,628,1810,628)
        for j,(k,val,c) in enumerate([
                ('All-zero blocks',f"{v['zero_pcm']:,}",MINT),
                ('Intervals over 12 ms',f"{v['intervals_over_12ms']:,}",ORANGE),
                ('Longest interval',f"{v['finish_interval_ms_p50_p99_max'][-1]:.1f} ms",ORANGE)]):
            x=[111,583,1238][j]
            p.type(x,741,val,74,'mono',c)
            p.type(x,815,k,38,'sans',PAPER)
        return p

    def draw_limit(self,t,dur):
        p=Paper()
        p.header('The worker’s limits','05 / 07','QNX SECURITY POLICY')
        p.type(103,293,'The model can only propose.',91,'book',maxw=1670)
        p.tag(107,398,'Worker log   /   Output write attempt')
        line=self.data.shell[4]['response'].rstrip()
        assert '\n' not in line and 'Permission denied' in line
        p.rect(104,439,1707,129,INK,17)
        p.type(144,517,line,39,'mono',MINT,maxw=1630)
        k=ease((t-dur*.27)/.74)
        p.type(96,772+32*(1-k),'−6',169,'book',BLUE)
        p.type(383,773,'dBFS',72,'book',BLUE)
        p.type(713,687,'Digital sample ceiling',49,'bold')
        p.body(713,756,'10,000 attack inputs per profile',40,1020)
        p.body(713,812,'Acoustic exposure was not measured.',35,1020)
        return p

    def draw_warning(self,t,dur):
        p=Paper(INK)
        p.header('What gets through mute?','06 / 07','VIRTIO SOUND   /   QNX 8.0')
        p.type(102,316,'Every fader muted.',109,'book',maxw=1690)
        p.tag(109,403,'A separate detector listens to both channels')
        for i in range(21):
            x=137+82.3*i
            col=POWDER if i<20 else ORANGE
            p.ruleline(x,473,x,691,p.rule,7)
            y=691
            p.rect(x-25,y-16,51,33,col,9)
            p.type(x,764,'×',40,'bold',p.muted,'c')
        p.body(107,846,'Siren ahead. Keep the volume low.',38,1598,c=ORANGE)
        return p

    def draw_siren(self,t,dur):
        d=self.data
        p=Paper(INK)
        p.header('The warning path','06 / 07','VIRTIO SOUND   /   FILE LOOP')
        alarm=1+(d.siren['first_end_ms']-6)/1000
        active=t>=alarm
        p.type(105,289,'Room opened.' if active else 'Room muted.',90,'book',MINT if active else PAPER)
        p.type(1812,280,'+78 ms' if active else 'Waiting',65,'mono',ORANGE if active else p.muted,'r')
        p.type(1811,344,'End of first active period' if active else 'Siren starts at 1.00 s',32,'sans',p.muted,'r')
        u=self.progress('siren',t)
        for j,(name,label) in enumerate([('street','Input'),('siren','Output')]):
            y=471+222*j
            p.type(106,y+14,label,43,'bold')
            p.wave(342,y,1465,171,d.waves[name][180],u,active=MINT if j else POWDER)
        x=342+1465/3.8
        p.ruleline(x,369,x,799,ORANGE,4)
        p.type(x,855,'Siren begins',35,'mono',ORANGE,'c')
        return p

    def draw_alarms(self,t,dur):
        p=Paper()
        p.header('The warning path','06 / 07','500 SIMULATED EVENTS')
        q=self.data.alarms
        p.type(105,279,'When the alarm arrived',88,'book',maxw=1658)
        p.type(102,467,str(q['joint_detection_and_level']),141,'book',BLUE)
        p.type(109,540,'correct name and',46,'bold')
        p.type(108,604,'full event level',46,'bold')
        p.body(108,709,'499 named correctly',39)
        p.body(108,768,'495 met the level in both ears',39,733)
        for j,ok in enumerate(self.data.success):
            x=977+33.2*(j%25)
            y=339+23.5*(j//25)
            c=BLUE if ok else BRICK
            if j/500>ease(t/1.12):
                c=p.rule
            if ok:
                p.dot(x,y,8,c)
            else:
                p.rect(x-10,y-10,21,21,c,3)
        p.rect(967,824,22,22,BRICK,3)
        p.type(1005,844,'4 fell short of the combined test',33,'bold',BRICK)
        return p

    def draw_ambulance(self,t,dur):
        d=self.data
        p=Paper()
        p.header('The warning path','06 / 07','FSD50K   /   QNX REPLAY')
        p.type(102,276,'A passing ambulance.',99,'book',maxw=1632)
        p.tag(109,394,'Input   /   %.2f seconds'%(d.ambulance['frames']/16000))
        p.wave(109,510,1031,154,d.waves['ambulance'][180],1,BLUE,progress=False)
        p.tag(109,671,'Output   /   All sliders muted',940,BRICK)
        p.ruleline(109,744,1140,744,BRICK,5)
        p.type(1240,450,'0',138,'book',BRICK)
        p.type(1241,519,f"of {d.road['blocks']:,} blocks",43,'bold',maxw=560)
        p.type(1241,578,'opened the room',43,'bold',maxw=560)
        s=d.field_sirens
        p.body(1243,704,f"Siren response on {s['siren']} of {s['files']}",38,566)
        p.body(1243,755,'siren-labelled files.',38,566)
        p.body(109,846,'Freesound 378257    /    13GPanska_Kubinova_Karolina    /    CC0',30,1682)
        return p

    def draw_score(self,t,dur):
        d=self.data
        p=Paper()
        p.header('Who benefits?','07 / 07','HASPI v2   /   MODERATE PROFILE')
        p.type(104,279,'20 higher.',91,'book',BLUE)
        p.type(620,279,'10 lower.',91,'it',BRICK)
        p.type(1806,264,'Mean  .537 to .598',39,'mono',INK,'r')
        p.body(110,369,'Change in estimated speech intelligibility   /   30 simulated scenes',38,1668)
        start=114
        step=56
        y=676
        p.ruleline(106,y,1803,y,MUTED,2)
        for j,(delta,label,row) in enumerate(d.scores):
            x=start+j*step
            reveal=ease((t-.011*j)/1.14)
            h=delta*480*reveal
            c=BLUE if h>0 else BRICK
            if t>dur*.67 and label!='scene_0012_cafe':
                c=blend(c,PAPER,.46*smooth((t-dur*.67)/.4))
            p.rect(x,y-h if h>0 else y+2,43,max(3,abs(h)),c,5)
            if label=='scene_0012_cafe':
                cafe=x+21
        p.type(1780,716,'0',28,'mono',p.muted,'r')
        p.ruleline(cafe,785,cafe,835,BRICK,3)
        p.ruleline(cafe,835,303,835,BRICK,3)
        p.type(326,849,'Café 12     %.3f to %.3f'%(d.cafe['unaided'],d.cafe['earshot']),37,'mono',BRICK)
        p.type(1804,849,'Model scores only',35,'bold',MUTED,'r')
        return p

    def meeting_panel(self,key,t,dur):
        p=Paper(BLUE)
        p.header('A recorded meeting','07 / 07','AMI CORPUS   /   ES2002a')
        p.tag(108,262,'Edinburgh   /   Four people at a table')
        p.type(98,438,'What are they',121,'book',maxw=1130)
        p.type(95,607,'designing?',157,'it',MINT,maxw=1075)
        # A conventional plan symbol for the meeting, with no inferred locations.
        x,y=1481,441
        p.rect(x-162,y-148,324,297,'#3263d8',113)
        for i in range(4):
            a=-45+90*i
            xx,yy=stereo_point(x,y,251,a)
            p.dot(xx,yy,54,PAPER)
            p.dot(xx,yy,35,BLUE)
        p.logo(x-64,y,126,MINT)
        if key=='ami':
            p.wave(104,778,1694,157,self.data.waves['ami'][180],self.progress('ami',t),upcoming='#95b6ff')
        else:
            p.body(110,796,'QNX return from two table microphones',40,1517,c=PAPER)
        return p

    def draw_meet(self,t,dur):
        return self.meeting_panel('meet',t,dur)

    def draw_ami(self,t,dur):
        return self.meeting_panel('ami',t,dur)

    def draw_close(self,t,dur):
        p=Paper()
        p.header('The listening room','07 / 07','RESEARCH PROTOTYPE')
        if t<min(2.2,dur*.32):
            p.type(106,367,'They’re designing',113,'book',maxw=1555)
            p.type(94,610,'a remote control.',169,'it',BLUE,maxw=1640)
            p.body(107,814,'AMI Meeting Corpus   /   ES2002a   /   02:12.4 to 02:18.2',35)
        else:
            p.type(100,316,'What did you catch?',114,'book',maxw=1650)
            p.type(98,466,'Try it yourself.',138,'it',BLUE,maxw=1600)
            p.ruleline(108,543,1815,543)
            p.type(107,637,'01',41,'mono',BLUE)
            p.type(207,637,'Open the blind test in the description',49,'bold')
            p.type(107,718,'02',41,'mono',BLUE)
            p.type(207,718,'Trace the crash with make lesson',49,'bold')
            p.body(108,832,'No physical hearing aid or human listening trial.',39,1510)
        return p

    def draw_credits(self,t,dur):
        p=Paper(INK)
        p.logo(107,171,119,MINT)
        p.type(275,214,'Earshot',119,'bold',PAPER)
        p.type(1810,198,'QNX Global Hackathon',41,'mono',MINT,'r')
        p.ruleline(109,283,1810,283)
        for j,(title,value) in enumerate([
          ('Platform','QNX 8.0   /   QEMU   /   qnx-hvf   /   ONNX Runtime'),
          ('Speech','UW Aurchestra   /   WeSpeaker   /   Clarity'),
          ('Recordings','LibriSpeech   /   AMI Consortium   /   Freesound'),
          ('Spatial audio','CIPIC   /   University of California, Davis'),
          ('Narration','Kokoro-82M   /   af_heart   /   Synthetic voice')]):
            y=383+j*101
            p.type(108,y,title,36,'bold',MINT)
            p.type(491,y,value,40,'sans',PAPER,maxw=1318)
        p.ruleline(108,856,1810,856)
        p.type(108,948,'Research software. Never rely on it for medical care or alarms.',39,'bold',PAPER,maxw=1704)
        return p
