"""Genera el icono de notificación (blanco sobre transparente): el logo de
AeonCrop a líneas, simplificado para que se lea a 24 dp. Huella ovalada
abierta, reloj de arena y brote. Salida: android/res/drawable-*/ic_stat_logo.png"""
import math
import os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}
U = 40  # px por unidad; lienzo de 24x24 unidades (rejilla de 24 dp)


def icon(lw=1.3, rings=2):
    N=24*U; im=Image.new('L',(N,N)); d=ImageDraw.Draw(im)
    w=int(lw*U)
    def P(x,y): return (x*U,y*U)
    def poly(pts,width=w):
        r=width/2
        for (x0,y0),(x1,y1) in zip(pts,pts[1:]):
            X0,Y0=P(x0,y0); X1,Y1=P(x1,y1)
            n=max(1,int(math.hypot(X1-X0,Y1-Y0)/2))
            for i in range(n+1):
                x=X0+(X1-X0)*i/n; y=Y0+(Y1-Y0)*i/n
                d.ellipse((x-r,y-r,x+r,y+r),fill=255)
    def arc(cx,cy,rx,ry,a0,a1,width=w,steps=80):
        pts=[(cx+rx*math.cos(math.radians(a0+(a1-a0)*i/steps)),cy+ry*math.sin(math.radians(a0+(a1-a0)*i/steps))) for i in range(steps+1)]
        poly(pts,width)
    def bez(p0,p1,p2,p3,steps=60):
        pts=[]
        for i in range(steps+1):
            t=i/steps; u=1-t
            pts.append((u**3*p0[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0], u**3*p0[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1]))
        return pts
    cx,cy=12,12.4
    sw=int(w*0.8)
    # huella: óvalos abiertos (cortes arriba, por donde sale el brote)
    arc(cx,cy,10.2,11.0,-62,212)
    arc(cx,cy,10.2,11.0,228,268)
    if rings>=2:
        arc(cx,cy,7.9,8.7,-22,198)
    # reloj de arena
    T,B,L,R=9.6,18.2,8.4,15.6
    poly([(L,T),(R,T)],sw); poly([(L,B),(R,B)],sw)
    m=(T+B)/2
    for (x0,x1) in ((L+0.6,10.9),(R-0.6,13.1)):
        poly(bez((x0,T),(x0,m-2.2),(x1,m-1.2),(x1,m)),sw)
        poly(bez((x1,m),(x1,m+1.2),(x0,m+2.2),(x0,B)),sw)
    # brote
    poly(bez((12,16.8),(12.5,14.2),(11.5,10.8),(12,6.4)),sw)
    lf=bez((12,6.4),(12.3,4.0),(14.4,2.6),(16.6,2.6))+bez((16.6,2.6),(16.4,5.0),(14.2,6.4),(12,6.4))[1:]
    poly(lf,sw); d.polygon([P(*q) for q in lf],fill=255)
    lf=bez((11.9,8.0),(11.0,6.2),(9.2,5.4),(7.6,5.6))+bez((7.6,5.6),(8.4,7.6),(10.2,8.3),(11.9,8.0))[1:]
    poly(lf,sw); d.polygon([P(*q) for q in lf],fill=255)
    d.pieslice((P(9.9,16.2)+P(14.1,19.8)),180,360,fill=255)
    return im



def main():
    m = icon()
    for dens, px in SIZES.items():
        d = os.path.join(ROOT, "android", "res", "drawable-" + dens)
        os.makedirs(d, exist_ok=True)
        out = Image.new("RGBA", (px, px), (255, 255, 255, 0))
        out.putalpha(m.resize((px, px), Image.LANCZOS))
        out.save(os.path.join(d, "ic_stat_logo.png"), optimize=True)


if __name__ == "__main__":
    main()
