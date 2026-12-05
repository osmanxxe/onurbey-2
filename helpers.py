import numpy as np, subprocess, os, sys, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W,H,FPS=1080,1920,30
FI='/usr/share/fonts/opentype/inter/Inter-BlackItalic.otf'
EMO=ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf',109)
GREEN=(46,230,90)
def emoji(ch,size):
    im=Image.new('RGBA',(160,160),(0,0,0,0)); ImageDraw.Draw(im).text((10,10),ch,font=EMO,embedded_color=True)
    im=im.crop(im.getbbox()); s=size/im.height
    return im.resize((int(im.width*s),size),Image.LANCZOS)
def line_img(parts,size):
    # parts: list of (text,color) or ('EMO',char)
    f=ImageFont.truetype(FI,size); pad=30
    widths=[]
    for p in parts:
        widths.append(emoji(p[1],int(size*0.95)).width+6 if p[0]=='EMO' else f.getlength(p[0]))
    tw=int(sum(widths))+pad*2; th=int(size*1.35)+pad*2
    im=Image.new('RGBA',(tw,th),(0,0,0,0)); d=ImageDraw.Draw(im)
    x=pad; base_y=pad
    for p,w in zip(parts,widths):
        if p[0]=='EMO':
            e=emoji(p[1],int(size*0.95)); im.alpha_composite(e,(int(x)+3,base_y+int(size*0.18)))
        else:
            d.text((x,base_y),p[0],font=f,fill=p[1],stroke_width=max(3,size//22),stroke_fill=(0,0,0))
        x+=w
    sh=Image.new('RGBA',im.size,(0,0,0,0)); sh.putalpha(im.getchannel('A').filter(ImageFilter.GaussianBlur(14)).point(lambda v:int(v*0.85)))
    out=Image.new('RGBA',im.size,(0,0,0,0)); out.alpha_composite(sh,(0,6)); out.alpha_composite(im)
    return out
WH=(255,255,255)
SKULL=emoji('💀',150)
small=ImageFont.truetype('/usr/share/fonts/opentype/inter/Inter-Medium.otf',26)
def ease(t): t=max(0,min(1,t)); return 1-(1-t)**3
def back(t):
    t=max(0,min(1,t)); c=2.2; return 1+(c+1)*(t-1)**3+c*(t-1)**2
def paste(base,im,cx,cy,s=1,a=1):
    if a<=0 or s<=0.02: return
    if abs(s-1)>1e-3: im=im.resize((max(1,int(im.width*s)),max(1,int(im.height*s))),Image.LANCZOS)
    if a<1: im=im.copy(); im.putalpha(im.getchannel('A').point(lambda v:int(v*a)))
    base.alpha_composite(im,(int(cx-im.width/2),int(cy-im.height/2)))
