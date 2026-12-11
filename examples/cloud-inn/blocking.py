"""Project local blocking guides through the intended nine-by-sixteen cameras."""
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import sys
HERE=Path(sys.argv[1]).resolve()
HERE.mkdir(parents=True, exist_ok=True)
W,H=540,960
V=np.array
FPS=30

def project_camera(eye,look,lens):
    def unit(v):return v/np.linalg.norm(v)
    forward=unit(V(look)-eye)
    right=unit(np.cross(forward,[0,1,0]))
    up=np.cross(right,forward)
    mat=np.stack([right,up,forward])
    def project(points):
        p=(V(points)-eye)@mat.T
        xy=p[:,:2]/np.maximum(p[:,2:],.08)*[lens,-lens]+[W/2,H/2]
        return xy,p[:,2].mean()
    return project

def cube(center,size,rot=0):
    x,y,z=V(size)*.5
    v=V([[-x,-y,-z],[x,-y,-z],[x,y,-z],[-x,y,-z],
         [-x,-y,z],[x,-y,z],[x,y,z],[-x,y,z]])
    c,s=math.cos(math.radians(rot)),math.sin(math.radians(rot))
    return v@V([[c,s,0],[-s,c,0],[0,0,1]])+center

def ease(a,b,t):
    f=min(1,max(0,(t-a)/(b-a)))
    return f*f*(3-2*f)

def scene(t,part):
    if part==4:
        eye=V([2.5,2.08,4.25+max(0,t-1.3)*1.3])
        look=[0,1.0,.5+max(0,t-1.3)*.8]
    else:
        eye=V([.1,1.1,5.6])
        look=[0,1.36,0]
    lens=895
    project=project_camera(eye,look,lens)
    im=Image.new('RGB',(W,H),'#c4d2db')
    d=ImageDraw.Draw(im)

    def block(pos,size,color,turn=0):
        points=cube(pos,size,turn)
        faces=[(0,1,2,3),(4,5,6,7),(0,4,7,3),(1,5,6,2),(2,3,7,6),(0,1,5,4)]
        shades=[.64,.85,.72,.79,1,.55]
        surface=[]
        for ids,k in zip(faces,shades):
            q,depth=project(points[list(ids)])
            if depth<=.2:continue
            surface.append((depth,q,tuple(int(c*k) for c in color)))
        for depth,q,col in sorted(surface,key=lambda row:-row[0]):
            d.polygon([tuple(v) for v in q],fill=col,outline=tuple(round(c*.74) for c in col),width=2)
    def drum(x,y,z,r1,r2,h,color):
        for j in range(16):
            aa=math.pi*j/16
            bb=math.pi*(j+1)/16
            points=[[x+r*math.cos(a),y+k,z+r*math.sin(a)] for a,r,k in [(aa,r1,0),(bb,r1,0),(bb,r2,h),(aa,r2,h)]]
            q,_=project(points)
            d.polygon([tuple(v) for v in q],fill=tuple(int(c*(.66+.31*math.sin(aa))) for c in color))
    def man(x,y,z,h,turn=0):
        block([x,y+h*.5,z],[.54,h,.42],(181,71,42),turn)
        block([x-turn*.004,y+h+.168,z],[.33,.336,.34],(254,213,158),turn)
    if part==4:
        block([0,-.08,-1.45],[3.6,.16,2.7],(143,105,66))
        u=min(1,t/1.02)
        z=-.63+1.6*u+max(0,t-1.08)**2*1.45
        sink=-.15*math.sin(math.pi*max(0,min(1,(t-1.02)/.36)))
        y=.78*4*u*(1-u)-.24*u+sink
        block([.74,-.07+sink,z if u==1 else .97],[1.25,.10,.18],(211,53,44),22)
        man(0,y,z,1.32-.58*ease(.66,1.05,t),-7)
        drum(0,-.34+sink,max(.97,z),.35,.62,.42,(245,50,33))
        return im
    block([0,-.085,0],[4.2,.17,3.8],(152,143,128))
    if part==1:
        x=-1.23+.99*ease(.04,.61,t)
        h=1.28-.51*ease(.56,.89,t)+.065*ease(.92,1.19,t)
        rim=2.98-1.12*min(1,t/.60)**2-.53*ease(.6,.9,t)+.064*ease(.92,1.19,t)
        bx=0
        jump=0
        stand=ease(.94,1.39,t)
    else:
        x=-.24-.19*ease(.64,1.13,t)+.23*ease(1.3,2.2,t)
        h=.82+.47*ease(.78,1.56,t)-.15*ease(2.09,2.26,t)+.11*ease(2.26,2.64,t)
        rim=1.35+1.68*ease(.68,1.61,t)
        bx=-1.95*ease(.68,1.6,t)
        u=max(0,min(1,(t-.17)/1.03))
        jump=.66*4*u*(1-u)
        stand=1
    bronze=(143,112,68)
    drum(bx,rim,-.38,1.32,.93,1.65,bronze)
    drum(bx,rim,-.38,1.34,1.34,.094,(190,147,69))
    man(x,0,.44,h,-12*(1-ease(.31,.64,t)) if part==1 else 0)
    dog=.66-.13*stand
    block([dog,.13+.15*stand+jump,.52],[.51-.22*stand,.26+.30*stand,.28],(224,146,51))
    block([dog-.177,.247+.405*stand+jump,.56],[.25,.24,.27],(255,190,96),-15)
    if part==2 and t>=.71:
        u=min(1,(t-.71)/1.5)
        cy=1.16+1.34*4*u*(1-u)-.29*u-.12*ease(2.16,2.28,t)+.09*ease(2.28,2.59,t)
        drum(.15-.18*u,cy,.93,.13,.23,.28,(38,239,226))
    return im

for part,names,frames in [(1,'托住',54),(2,'震灯',83),(4,'跳勺',52)]:
    if (HERE/(names+'.mp4')).exists(): continue
    stream=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','540x960','-r','24','-i','-','-an','-c:v','libx264','-crf','15','-pix_fmt','yuv420p',str(HERE/(names+'.mp4'))],stdin=subprocess.PIPE)
    for f in range(frames):
        stream.stdin.write(scene(f/24,part).tobytes())
    stream.stdin.close()
    if stream.wait(): raise RuntimeError('render error')
