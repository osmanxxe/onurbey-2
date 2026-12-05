"""Nasdaq Kaplani bulut hisse videosu.
  python3 hisse.py analyze SYM [SYM...]      -> her sembol icin hedef gun, dip/zirve, yuzde (JSON satirlari)
  python3 hisse.py render cfg.json [stills] -> video (ya da still_3.0.jpg / still_12.0.jpg)
cfg: {"sym":..,"amount":150000,"intro":url_or_path,"phonk":url_or_path,"out":"video.mp4","dur_text":"3 Saat Bile Olmadan","when_text":"Bugün Saat 18:45'te"}
"""
import sys, os, json, math, subprocess, urllib.request, datetime as dt, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers as M
IST=dt.timezone(dt.timedelta(hours=3))
UA={'User-Agent':'Mozilla/5.0'}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=30).read()
def fetch(sym,latest=False):
    d=json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1m&includePrePost=true"))['chart']['result'][0]
    m=d['meta']; off=m['currentTradingPeriod']['regular']['gmtoffset']; ts=d['timestamp']; c=d['indicators']['quote'][0]['close']
    bars=[(t,v) for t,v in zip(ts,c) if v]
    et=lambda t: dt.datetime.fromtimestamp(t+off,dt.timezone.utc)
    days={}
    for t,v in bars: days.setdefault(et(t).date(),[]).append((t,v))
    # hedef gun: normal seans (09:30-16:00 ET) bari olan en son gun
    def has_reg(L): return any(9*60+30<=et(t).hour*60+et(t).minute<16*60 for t,_ in L)
    cand=[k for k in sorted(days) if has_reg(days[k])]
    tday=sorted(days)[-1] if latest else cand[-1]; L=days[tday]
    prev=[k for k in cand if k<tday]
    pc=None
    if prev:
        R=[(t,v) for t,v in days[prev[-1]] if 9*60+30<=et(t).hour*60+et(t).minute<16*60]
        pc=R[-1][1] if R else None
    pc=pc or m.get('chartPreviousClose')
    return dict(sym=sym,name=m.get('longName') or m.get('shortName') or sym,exch=m.get('fullExchangeName') or m.get('exchangeName'),
                tday=str(tday),bars=L,prevclose=pc,off=off)
def drawup(L):
    best=(1,0,0); mi=0
    for j in range(1,len(L)):
        if L[j-1][1]<L[mi][1]: mi=j-1
        r=L[j][1]/L[mi][1]
        if r>best[0]: best=(r,mi,j)
    return best
def ist(t): return dt.datetime.fromtimestamp(t,IST)
def session(t,off):
    e=dt.datetime.fromtimestamp(t+off,dt.timezone.utc); mm=e.hour*60+e.minute
    return 'pre' if mm<570 else ('reg' if mm<960 else 'post')
def analyze(sym,latest=False):
    D=fetch(sym,latest); L=D['bars']; r,i,j=drawup(L)
    lo,hi=L[i],L[j]
    return dict(sym=sym,name=D['name'],exch=D['exch'],tday=D['tday'],low=lo[1],low_ist=ist(lo[0]).strftime('%Y-%m-%d %H:%M'),low_session=session(lo[0],D['off']),
                high=hi[1],high_ist=ist(hi[0]).strftime('%Y-%m-%d %H:%M'),high_session=session(hi[0],D['off']),pct=round((r-1)*100,2),
                minutes=int((hi[0]-lo[0])/60),prevclose=D['prevclose'],last=L[-1][1])
# ---------------- grafik ekrani (kendi tasarimimiz) ----------------
FD='/usr/share/fonts/opentype/inter/'
def F(n,s): return ImageFont.truetype(FD+n,s)
SESS_TR={'pre':'Piyasa öncesi','reg':'Piyasa saatleri','post':'Piyasa sonrası'}
def fmtp(p): return ('$%.4f'%p if p<1 else '$%.2f'%p).replace('.',',')
def fmtpct(x): return ('%' if x>=0 else '-%')+('%.2f'%abs(x)).replace('.',',')
def screen(D,idx,W=1000,H=1500):
    L=D['bars']; off=D['off']; pc=D['prevclose'] or L[0][1]
    im=Image.new('RGB',(W,H),(0,0,0)); d=ImageDraw.Draw(im)
    t,v=L[idx]; ch=(v/pc-1)*100
    d.text((50,70),D['sym'],font=F('Inter-Bold.otf',64),fill=(240,240,240))
    tw=F('Inter-Bold.otf',64).getlength(D['sym'])
    d.rounded_rectangle([70+tw,78,70+tw+250,132],12,fill=(36,38,46)); d.text((88+tw,86),'Uzatılmış seans',font=F('Inter-SemiBold.otf',30),fill=(220,220,225))
    d.text((50,165),D['name'][:34],font=F('Inter-Regular.otf',42),fill=(225,225,230))
    d.text((50,235),fmtp(v),font=F('Inter-Bold.otf',110),fill=(250,250,250))
    pw=F('Inter-Bold.otf',110).getlength(fmtp(v))
    col=(60,220,130) if ch>=0 else (255,110,80)
    d.text((70+pw,290),fmtpct(ch),font=F('Inter-SemiBold.otf',56),fill=col)
    # grafik alani
    x0,x1,y0,y1=20,W-20,560,1260
    e=lambda tt: dt.datetime.fromtimestamp(tt+off,dt.timezone.utc)
    day0=e(L[0][0]).replace(hour=4,minute=0,second=0); T0=L[0][0]-(e(L[0][0])-day0).total_seconds(); T1=T0+16*3600
    vals=[b[1] for b in L]; lo,hi=min(vals+[pc]),max(vals+[pc]); pad=(hi-lo)*0.08 or hi*0.05
    X=lambda tt: x0+(tt-T0)/(T1-T0)*(x1-x0); Y=lambda p: y1-(p-lo+pad)/(hi-lo+2*pad)*(y1-y0)
    yb=Y(pc)
    for xx in range(x0,x1,22): d.line([(xx,yb),(xx+10,yb)],fill=(90,90,95),width=3)
    pts=[(X(a),Y(b)) for a,b in L]
    tx=X(t)
    left=[p for p,b in zip(pts,L) if b[0]<=t]; right=[p for p,b in zip(pts,L) if b[0]>=t]
    if len(left)>1: d.line(left,fill=(46,200,110),width=5,joint='curve')
    if len(right)>1: d.line(right,fill=(80,84,96),width=5,joint='curve')
    # crosshair + parmak
    d.line([(tx,y0-40),(tx,y1+30)],fill=(150,150,155),width=3)
    ty=Y(v); g=Image.new('RGBA',(W,H),(0,0,0,0)); gd=ImageDraw.Draw(g)
    gd.ellipse([tx-55,ty-55,tx+55,ty+55],fill=(255,255,255,38)); gd.ellipse([tx-16,ty-16,tx+16,ty+16],fill=(46,220,120,255))
    im=Image.alpha_composite(im.convert('RGBA'),g).convert('RGB'); d=ImageDraw.Draw(im)
    lab=SESS_TR[session(t,off)]+' '; lab2=fmtpct(ch); tm=dt.datetime.fromtimestamp(t,IST).strftime('%H:%M')
    f1=F('Inter-Medium.otf',40); wl=f1.getlength(lab)+f1.getlength(lab2)
    lx=min(max(tx-wl/2,20),W-20-wl)
    d.text((lx,y0-150),lab,font=f1,fill=(235,235,240)); d.text((lx+f1.getlength(lab),y0-150),lab2,font=f1,fill=col)
    d.text((tx,y0-75),tm,font=f1,fill=(170,170,175),anchor='mm')
    # alt sekmeler
    fx=F('Inter-SemiBold.otf',34)
    for k,s in enumerate(['24S','1G','1H','1A','3A','1Y','5Y']):
        bx=40+k*132; d.rounded_rectangle([bx,1330,bx+110,1400],14,outline=(70,70,78),width=2,fill=(40,42,50) if k==0 else None)
        d.text((bx+55,1365),s,font=fx,fill=(230,230,235),anchor='mm')
    price_box=(40,235,70+pw+fx.getlength(fmtpct(ch))+60,365); tip_box=(lx-10,y0-160,lx+wl+10,y0-40)
    return im,price_box,tip_box
# ---------------- video ----------------
def render(C,stills=False):
    D=fetch(C['sym'],C.get('day')=='latest'); r,i,j=drawup(D['bars'])
    A_img,A_pb,_=screen(D,i); B_img,B_pb,_=screen(D,j)
    W,H,FPS=1080,1920,30; CUT,END=float(C.get('cut',3.5)),float(C.get('end',13.0))
    pct=(r-1)*100; res=C['amount']*r
    def tl(x):
        x=int(round(x)); mil,rest=divmod(x,1000000); bin_,son=divmod(rest,1000)
        s=[]
        if mil: s.append(f"{mil} MİLYON")
        if bin_: s.append(f"{bin_} BİN")
        if son: s.append(str(son))
        return ' '.join(s)+' TL'
    WH=(255,255,255); G=M.GREEN
    amt=f"{C['amount']:,}".replace(',','.')
    TA=[M.line_img([(C['when_text'],WH)],76),M.line_img([(amt+"₺'Lik",WH)],108),M.line_img([("Almış Olsaydınız",WH),('EMO','🤔'),("‼",(255,40,40))],86)]
    TB=[M.line_img([(C['dur_text'],WH)],78),M.line_img([(tl(res),G)],112),M.line_img([("Olurdu",WH),('EMO','✅'),('EMO','🤑')],92)]
    HOOK=M.line_img([(amt+'₺ → ',WH),(tl(res),G)],60)
    lab=F('Inter-Black.otf',34); small=F('Inter-Medium.otf',24)
    def rounded(im,rr=34):
        m=Image.new('L',im.size,0); ImageDraw.Draw(m).rounded_rectangle([0,0,im.width-1,im.height-1],rr,fill=255); o=im.convert('RGBA'); o.putalpha(m); return o
    def glow(base,box,z,ox,oy,a,label,spot=0):
        x0,y0,x1,y1=[ox+box[0]*z,oy+box[1]*z,ox+box[2]*z,oy+box[3]*z]; p=10
        if spot>0:
            ov=Image.new('RGBA',(W,H),(0,0,0,int(200*spot))); ImageDraw.Draw(ov).rounded_rectangle([x0-p,y0-p,x1+p,y1+p],22,fill=(0,0,0,0)); base.alpha_composite(ov)
        if a<=0: return
        Lr=Image.new('RGBA',(W,H),(0,0,0,0)); ImageDraw.Draw(Lr).rounded_rectangle([x0-p,y0-p,x1+p,y1+p],22,outline=G+(int(255*a),),width=7)
        base.alpha_composite(Lr.filter(ImageFilter.GaussianBlur(12))); base.alpha_composite(Lr)
        tw=lab.getlength(label)+44; pill=Image.new('RGBA',(int(tw),62),(0,0,0,0)); pd=ImageDraw.Draw(pill)
        pd.rounded_rectangle([0,0,tw-1,61],31,fill=G+(255,)); pd.text((22,9),label,font=lab,fill=(0,0,0))
        M.paste(base,pill,min(W-24-tw/2,x1+p-tw/2),max(40,y0-p-44),0.6+0.4*M.back(a),a)
    def frame(T):
        base=Image.new('RGBA',(W,H),(0,0,0,255)); t=T if T<CUT else T-CUT; shot,pb=(A_img,A_pb) if T<CUT else (B_img,B_pb)
        if T<CUT: z=1.0+0.03*(t/CUT); dk=1-0.25*max(0,(t-(CUT-1))/1)
        else: z=1.0+0.03*(t/(END-CUT))+0.05*math.exp(-t*8); dk=1-0.3*M.ease((t-0.15)/0.5)
        im=ImageEnhance.Brightness(shot.resize((int(shot.width*z),int(shot.height*z)),Image.LANCZOS)).enhance(dk)
        ox,oy=W/2-im.width/2,930-im.height/2; base.alpha_composite(rounded(im),(int(ox),int(oy)))
        ys=[1010,1130,1260]
        if T<CUT:
            glow(base,pb,z,ox,oy,M.ease((t-0.5)/0.3),'EN DÜŞÜK',spot=0.5*M.ease((t-0.4)/0.4))
            for k,(Lm,y) in enumerate(zip(TA,ys)):
                kk=(t+0.3-0.12*k)/0.25; M.paste(base,Lm,W/2,y,0.5+0.5*M.back(kk),M.ease(kk*1.5))
        else:
            glow(base,pb,z,ox,oy,M.ease((t-0.2)/0.4),'ZİRVE +'+fmtpct(pct),spot=0.85*M.ease((t-0.15)/0.5))
            for k,(Lm,y) in enumerate(zip(TB,ys)):
                kk=(t-0.35-0.22*k)/0.22; sh=(14*math.exp(-(t-0.57)*6)*math.sin(t*95)) if (k==1 and t>0.57) else 0
                M.paste(base,Lm,W/2+sh,y+sh*0.4,1+0.7*(1-M.ease(kk)),M.ease(kk*1.3))
            kk=(t-1.3)/0.35; M.paste(base,M.SKULL,W/2,1470,0.4+0.6*M.back(kk),M.ease(kk*2))
            fl=max(0,1-t/0.18)
            if fl>0: base.alpha_composite(Image.new('RGBA',(W,H),(255,255,255,int(230*fl**2))))
        M.paste(base,HOOK,W/2,100,1,1)
        ImageDraw.Draw(base).text((W/2,H-70),"Varsayımsal hesaplama • Yatırım tavsiyesi değildir • Veri: Yahoo Finance (İstanbul saati)",font=small,fill=(140,140,140),anchor='mm')
        fade=min(1,T/0.5) if T<CUT else min(1,(END-T)/0.6)
        if fade<1: base.alpha_composite(Image.new('RGBA',(W,H),(0,0,0,int(255*(1-max(0,fade))))))
        return base.convert('RGB')
    if stills:
        fa=frame(1.0); fb=frame(CUT+2.0); fa.save('still_a.jpg',quality=88); fb.save('still_b.jpg',quality=88); fa.save('still_3.0.jpg',quality=88); frame(12.0).save('still_12.0.jpg',quality=88); print(json.dumps(dict(pct=round(pct,2),result=tl(res)),ensure_ascii=False)); return
    def part(a,b,out):
        p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-crf','18','-preset','veryfast','-pix_fmt','yuv420p',out],stdin=subprocess.PIPE)
        for q in range(round(a*FPS),round(b*FPS)): p.stdin.write(frame(q/FPS).tobytes())
        p.stdin.close(); return p.wait()
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing as mp
    q=END/4; parts=[(round(k*q,2),(round((k+1)*q,2) if k<3 else END),f'p{k}.mp4') for k in range(4)]
    ctx=mp.get_context('fork'); global _part; _part=part
    with ProcessPoolExecutor(4,mp_context=ctx) as ex: assert all(x==0 for x in ex.map(_call,parts))
    open('parts.txt','w').write(''.join(f"file {p[2]}\n" for p in parts))
    subprocess.run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i','parts.txt','-c','copy','v.mp4'],check=True)
    audio(C,'a.wav',CUT,END)
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i','v.mp4','-i','a.wav','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',C['out']],check=True)
    print('OK',C['out'],json.dumps(dict(pct=round(pct,2),result=tl(res)),ensure_ascii=False))
def _call(a): return _part(*a)
def load(f,sr=44100):
    if f.startswith('http'):
        p='/tmp/'+os.path.basename(f)
        if not os.path.exists(p): open(p,'wb').write(get(f))
        f=p
    r=subprocess.run(['ffmpeg','-loglevel','error','-i',f,'-ac','2','-ar',str(sr),'-f','f32le','-'],capture_output=True)
    return np.frombuffer(r.stdout,np.float32).reshape(-1,2).copy()
def find_drop(P,sr=44100):
    m=P.mean(1); hop=int(sr*0.05)
    e=np.array([np.sqrt((m[i:i+hop]**2).mean()) for i in range(0,len(m)-hop,hop)])
    k=int(sr/120); lp=np.convolve(m,np.ones(k)/k,'same')
    b=np.array([np.sqrt((lp[i:i+hop]**2).mean()) for i in range(0,len(m)-hop,hop)])
    sc=0.5*e/(e.max()+1e-9)+0.5*b/(b.max()+1e-9)
    w=int(3/0.05); best=(0,None)
    for i in range(w,len(sc)-int(9/0.05)):
        after=sc[i:i+w].mean(); before=sc[i-w:i].mean()
        if after>=0.6*sc.max():
            r=after/(before+0.03)
            if r>best[0]: best=(r,i)
    if best[1] is None or best[0]<1.3:
        i=int(np.argmax(sc>0.7*sc.max()))
    else:
        i=best[1]; i0=max(0,i-int(1/0.05)); i=i0+int(np.argmax(sc[i0:i+int(1/0.05)]>0.55*sc.max()))
    return i*0.05
def audio(C,out,CUT,END,sr=44100):
    P=load(C['phonk']); I=load(C['intro']); drop=find_drop(P,sr)
    N=int(END*sr); o=np.zeros((N,2)); st=2.0
    L=CUT-0.1; seg=I[int(st*sr):int(st*sr)+int(L*sr)]; t=np.arange(len(seg))/sr
    env=np.clip(t/0.6,0,1)*np.clip((L-t)/0.35,0,1); o[:len(seg)]+=seg*env[:,None]*(0.12/(np.sqrt((seg**2).mean())+1e-6))
    ps=P[int((drop-0.03)*sr):][:N-int(CUT*sr)]; t2=np.arange(len(ps))/sr; env2=np.clip((len(ps)/sr-t2)/1.0,0,1)
    o[int(CUT*sr):int(CUT*sr)+len(ps)]+=ps*env2[:,None]*(0.30/(np.sqrt((ps**2).mean())+1e-6))
    rng=np.random.default_rng(1); n=int(1.6*sr); tt=np.arange(n)/sr; x=rng.standard_normal(n); y=np.zeros(n); s=0; a=np.linspace(.01,.4,n)
    for i in range(n): s+=a[i]*(x[i]-s); y[i]=s
    o[int(max(0,CUT-1.7)*sr):int(max(0,CUT-1.7)*sr)+n]+=(y*(tt/1.6)**2.5*0.35)[:,None]
    n=int(2*sr); tt=np.arange(n)/sr; f=28+100*np.exp(-tt*8); bm=np.tanh(np.sin(2*np.pi*np.cumsum(f)/sr)*np.exp(-tt*1.6)*1.5)*0.45
    o[int(CUT*sr):int(CUT*sr)+n]+=bm[:,None]; o=np.tanh(o*1.1)/np.tanh(1.1); o=o/np.abs(o).max()*0.93
    wv=wave.open(out,'wb'); wv.setnchannels(2); wv.setsampwidth(2); wv.setframerate(sr); wv.writeframes((o*32767).astype(np.int16).tobytes()); wv.close()
if __name__=='__main__':
    if sys.argv[1] in ('analyze','analyze-latest'):
        for s in sys.argv[2:]:
            try: print(json.dumps(analyze(s,sys.argv[1]=='analyze-latest'),ensure_ascii=False))
            except Exception as ex: print(json.dumps(dict(sym=s,error=str(ex))))
    else:
        render(json.load(open(sys.argv[2])),stills=len(sys.argv)>3)
