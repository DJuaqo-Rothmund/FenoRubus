import sys, os, math
import numpy as np
from PIL import Image
S = sys.argv[1]; OUT = S + "/video_out/frames"
W, H, FPS = 1920, 1080, 60
WHITE = (255, 255, 255, 255)

# --- logo: cuadros de la animación de dibujo, solo la marca (sin el nombre)
la = sorted(os.listdir(S + "/video_out/logoanim60"))
last = Image.open(f"{S}/video_out/logoanim60/{la[-1]}").convert("RGBA")
a = np.asarray(last)[..., 3]
rows = np.nonzero(a.max(1) > 0)[0]
cut = int(rows.max() * .80)  # el nombre está abajo
bb = Image.fromarray(a[:cut]).getbbox()
LOGO_H = 900
def logo_frame(i):
    im = Image.open(f"{S}/video_out/logoanim60/{la[min(i, len(la)-1)]}").convert("RGBA").crop(bb)
    k = LOGO_H / im.height
    return im.resize((int(im.width * k), LOGO_H), Image.LANCZOS)
LOGO = logo_frame(len(la) - 1)


from scipy import ndimage
def paste(canvas, im, x, y, op=1.0, sx=1.0, sy=1.0, anchor="bottom"):
    if op <= 0: return
    if sx != 1 or sy != 1:
        nw, nh = max(1, int(im.width * sx)), max(1, int(im.height * sy))
        im2 = im.resize((nw, nh), Image.LANCZOS)
        x = int(x + (im.width - nw) / 2); y = int(y + (im.height - nh)) if anchor == "bottom" else int(y + (im.height - nh) / 2)
        im = im2
    if op < 1:
        im = im.copy(); im.putalpha(Image.eval(im.getchannel("A"), lambda v: int(v * op)))
    canvas.alpha_composite(im, (int(x), int(y)))

from PIL import ImageDraw
def load_pose(path):
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).astype(float)
    alpha = np.clip((a[..., 3] - 60) / 140, 0, 1)
    lab, n = ndimage.label(alpha > .5)
    if n:
        sz = ndimage.sum(alpha > .5, lab, range(1, n + 1))
        alpha = alpha * ndimage.binary_dilation(np.isin(lab, 1 + np.nonzero(sz >= 25)[0]), iterations=2)
    a[..., 3] = alpha * 255
    im = Image.fromarray(a.astype(np.uint8), "RGBA")
    k = .84                                   # margen arriba para el salto
    im = im.resize((int(W * k), int(H * k)), Image.LANCZOS)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0)); out.alpha_composite(im, ((W - im.width) // 2, H - im.height - 40))
    return out

def split_pose(im):
    al = np.asarray(im)[..., 3].astype(float)
    mid = W // 2
    cols = al[:, mid - 140: mid + 140].sum(0)
    x = mid - 140 + int(np.argmin(cols))
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); R = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    L.paste(im.crop((0, 0, x, H)), (0, 0)); R.paste(im.crop((x, 0, W, H)), (x, 0))
    return L, R

STAND = load_pose(S + "/video_in/parados.webp")
FIVE = load_pose(S + "/video_in/highfive.webp")
SL, SR = split_pose(STAND); FL, FR = split_pose(FIVE)
def bbox(im): return im.getbbox()
def center(im): b = bbox(im); return ((b[0] + b[2]) / 2, b[3])   # centro x, pies y
cSL, cSR, cFL, cFR = map(center, (SL, SR, FL, FR))

def ease(t): t = min(1, max(0, t)); return 1 - (1 - t) ** 3
def smooth(t): t = min(1, max(0, t)); return t * t * (3 - 2 * t)

def put(canvas, sprite, dx=0, dy=0, op=1.0, sx=1.0, sy=1.0, foot=None, rot=0.0):
    """Dibuja un personaje (lienzo completo) movido dx,dy y estirado desde sus pies."""
    if op <= 0: return
    im = sprite
    if sx != 1 or sy != 1:
        b = bbox(sprite); cx, fy = foot or ((b[0] + b[2]) / 2, b[3])
        crop = sprite.crop(b); nw, nh = max(1, int(crop.width * sx)), max(1, int(crop.height * sy))
        crop = crop.resize((nw, nh), Image.LANCZOS)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); im.alpha_composite(crop, (int(cx - nw / 2), int(fy - nh)))
    if rot:
        b = bbox(im) or (0, 0, W, H); cx, fy = (b[0] + b[2]) / 2, b[3]
        im = im.rotate(rot, resample=Image.BICUBIC, center=(cx, fy))
    if op < 1:
        im = im.copy(); im.putalpha(Image.eval(im.getchannel("A"), lambda v: int(v * op)))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(im, (0, 0))
    lay = lay.transform(lay.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy))
    if canvas is None:
        return lay
    canvas.alpha_composite(lay)


rng = np.random.default_rng(7)
# --- la fusión (Aeon con arena azul y magenta), volteada para que lo magenta quede a la izquierda
FUS = Image.open(S + "/video_in/fusion.png").convert("RGBA").transpose(Image.FLIP_LEFT_RIGHT)
bL, bR = bbox(SL), bbox(SR)
char_h = max(bL[3] - bL[1], bR[3] - bR[1])
k = char_h * 1.08 / FUS.height
FUS = FUS.resize((int(FUS.width * k), int(FUS.height * k)), Image.LANCZOS)
feet = max(bL[3], bR[3])
fx, fy = (W - FUS.width) // 2, feet - FUS.height
FUSC = Image.new("RGBA", (W, H), (0, 0, 0, 0)); FUSC.alpha_composite(FUS, (fx, fy))
YY_, XX_ = np.mgrid[0:H, 0:W]
MIX = Image.open(S + "/video_in/mezcla.png").convert("RGBA").transpose(Image.FLIP_LEFT_RIGHT)
MIX = MIX.resize(FUS.size, Image.LANCZOS)
MIXC = Image.new("RGBA", (W, H), (0, 0, 0, 0)); MIXC.alpha_composite(MIX, (fx, fy))
fcx = fx + FUS.width / 2

T = {"draw": 2.0, "hold": 0.4, "morph": 1.7, "mix": 0.6, "sep": 1.2, "fus": 0.35, "stretch": 0.7, "mitosis": 1.8,
     "look": 0.5, "prep": 0.25, "up": 0.40, "five": 0.55, "down": 0.40, "land": 0.35, "end": 1.2}
total = sum(T.values()); N = int(total * FPS)
lx0, ly0 = (W - LOGO.width) // 2, (H - LOGO.height) // 2
def classify(rgb):
    r, g, b = [rgb[..., k] for k in range(3)]
    mx, mn = rgb.max(-1), rgb.min(-1); c = mx - mn + 1e-6
    h = np.where(mx == r, ((g - b) / c) % 6, np.where(mx == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    sat = c / (mx + 1e-6)
    cls = np.full(r.shape, 0)
    cls[(h >= 200) & (h < 270) & (sat > .3)] = 2
    cls[((h >= 300) | (h < 20)) & (sat > .3)] = 1
    cls[mx < 90] = 3
    return cls

def sample(im, x0, y0, step=3):
    a = np.asarray(im).astype(float)
    ys, xs = np.nonzero(a[::step, ::step, 3] > 160)
    ys, xs = ys * step, xs * step
    rgb = a[ys, xs, :3]
    return np.stack([xs + x0, ys + y0], 1).astype(float), rgb, classify(rgb)

sp, sc, scl = sample(LOGO, lx0, ly0)
tp, tc, tcl = sample(MIXC, 0, 0)
P0, P1, C0, C1 = [], [], [], []
for k in (0, 1, 2, 3):
    a_idx = np.nonzero(scl == k)[0]; b_idx = np.nonzero(tcl == k)[0]
    if k == 3 and len(a_idx) == 0: a_idx = np.nonzero(scl == 0)[0]
    if len(a_idx) == 0 or len(b_idx) == 0: continue
    n = len(b_idx)
    a_pick = a_idx[rng.integers(0, len(a_idx), n)]
    oa = a_pick[np.argsort(sp[a_pick, 0] + rng.normal(0, 30, n))]; ob = b_idx[np.argsort(tp[b_idx, 0])]
    P0.append(sp[oa]); P1.append(tp[ob]); C0.append(sc[oa]); C1.append(tc[ob])
P0, P1, C0, C1 = map(np.concatenate, (P0, P1, C0, C1))
M = len(P0)
delay = rng.uniform(0, .35, M) + (P1[:, 0] - P1[:, 0].min()) / (np.ptp(P1[:, 0]) + 1) * .15
ctrl = (P0 + P1) / 2 + np.stack([rng.normal(0, 160, M), -np.abs(rng.normal(120, 90, M))], 1)
size = rng.uniform(1.6, 3.4, M)
def ease_io(t): t = np.clip(t, 0, 1); return np.where(t < .5, 4 * t ** 3, 1 - (-2 * t + 2) ** 3 / 2)


offL = (cFL[0] - cSL[0], cFL[1] - cSL[1]); offR = (cFR[0] - cSR[0], cFR[1] - cSR[1])
LIFT = 90
marks = {}; acc = 0
for k_, v in T.items(): marks[k_] = (acc, acc + v); acc += v
def ph(name, t): a_, b_ = marks[name]; return (t - a_) / (b_ - a_)

# mitades de la fusión (con el cuello de la división curvo, no recto)
STRK = 1.25
_fb = FUSC.getbbox(); _cr = FUSC.crop(_fb)
_cr = _cr.resize((int(_cr.width * STRK), int(_cr.height * .94)), Image.LANCZOS)
STR = Image.new("RGBA", (W, H), (0, 0, 0, 0)); STR.alpha_composite(_cr, (int(fcx - _cr.width / 2), int(feet - _cr.height)))
FA = np.asarray(STR).astype(float)
STRW = _cr.width
YY, XX = YY_, XX_
fb = FUSC.getbbox(); fcy = (fb[1] + fb[3]) / 2; fh = fb[3] - fb[1]
def halves(p):
    """Mitosis: el cuello se abre primero al medio (cintura) y luego arriba y abajo."""
    R = p * (STRW * .30)
    neck = R * np.clip(1 - ((YY - fcy) / (fh * .55)) ** 2, 0, 1) + max(0, p - .5) * STRW * .5
    d = np.abs(XX - fcx)
    keep = np.clip((d - neck) / 14 + .5, 0, 1)
    a = FA.copy(); a[..., 3] *= keep
    L = a.copy(); L[XX >= fcx] = 0
    Rr = a.copy(); Rr[XX < fcx] = 0
    return Image.fromarray(L.astype(np.uint8), "RGBA"), Image.fromarray(Rr.astype(np.uint8), "RGBA")

cFusL = (fcx - STRW / 4, feet); cFusR = (fcx + STRW / 4, feet)
for f in range(N):
    t = f / FPS
    c = Image.new("RGBA", (W, H), WHITE)
    if t < marks["draw"][1]:
        paste(c, logo_frame(int(t * FPS)), lx0, ly0)
    elif t < marks["hold"][1]:
        u = ph("hold", t); s_ = 1 + .03 * math.sin(u * math.pi)
        paste(c, LOGO, lx0, ly0, sx=s_, sy=s_, anchor="center")
    elif t < marks["morph"][1]:
        u = ph("morph", t)
        paste(c, LOGO, lx0, ly0, op=float(max(0, 1 - u * 4)))
        q = ease_io((u - delay) / .55)[:, None]
        pos = (1 - q) ** 2 * P0 + 2 * (1 - q) * q * ctrl + q ** 2 * P1
        col = (C0 * (1 - q) + C1 * q).astype(int)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        alpha = int(255 * (1 - np.clip((u - .82) / .18, 0, 1)))
        for (x, y), cc, r in zip(pos, col, size):
            d.ellipse((x - r, y - r, x + r, y + r), fill=(int(cc[0]), int(cc[1]), int(cc[2]), alpha))
        c.alpha_composite(lay)
        put(c, MIXC, op=float(np.clip((u - .72) / .28, 0, 1)))
    elif t < marks["mix"][1]:
        b = math.sin(ph("mix", t) * math.pi)             # la mezcla respira
        put(c, MIXC, sx=1 - .015 * b, sy=1 + .03 * b)
    elif t < marks["sep"][1]:
        # la arena ciruela se separa en magenta y azul, desde el centro hacia afuera
        u = smooth(ph("sep", t)); tt = ph("sep", t)
        r = u * FUS.width * .62
        wave = 18 * np.sin(YY / 37.0 + tt * 7) + 11 * np.sin(YY / 13.0 - tt * 11)   # frente que ondula
        m = np.clip((r + wave * min(1, u * 3) - np.abs(XX - fcx)) / 46 + .5, 0, 1)[..., None]
        out = np.asarray(MIXC).astype(float) * (1 - m) + np.asarray(FUSC).astype(float) * m
        put(c, Image.fromarray(out.astype(np.uint8), "RGBA"))
    elif t < marks["fus"][1]:
        b = math.sin(ph("fus", t) * math.pi)            # la fusión respira
        put(c, FUSC, sx=1 - .015 * b, sy=1 + .03 * b)
    elif t < marks["stretch"][1]:
        v = ph("stretch", t); q = smooth(v)              # se ensancha como gelatina antes de dividirse
        jig = .025 * math.sin(v * math.pi * 3) * (1 - v)
        put(c, FUSC, sx=1 + (STRK - 1) * q + jig, sy=1 - .06 * q - jig)
    elif t < marks["mitosis"][1]:
        # mitosis orgánica: una membrana gelatinosa une a los dos mientras se separan y se corta sola
        u = ph("mitosis", t)
        def back(x, k=1.25):                             # llega con un pequeño sobrepaso
            x = min(1, max(0, x)); return 1 + (k + 1) * (x - 1) ** 3 + k * (x - 1) ** 2
        eL, eR = back(u / .9), back((u - .06) / .9)
        sqL, sqR = 1 - .2 * (1 - min(1, u / .7)), 1 - .2 * (1 - min(1, (u - .06) / .7))
        tilt = 7 * math.sin(min(1, u / .8) * math.pi)    # se inclinan hacia afuera y vuelven
        appear = smooth(u / .30)
        gL = .62 + .38 * smooth(u / .55); gR = .62 + .38 * smooth((u - .06) / .55)   # crecen desde adentro
        lL = put(None, SL, dx=(fcx - cSL[0]) * (1 - eL), op=appear, sx=sqL * gL, sy=(2 - sqL) * gL, rot=tilt)
        lR = put(None, SR, dx=(fcx - cSR[0]) * (1 - eR), op=appear, sx=sqR * gR, sy=(2 - sqR) * gR, rot=-tilt)
        # membrana: unión suavizada de los dos cuerpos (efecto «gota»), se adelgaza y se corta
        aL = np.asarray(lL.getchannel("A")).astype(float) / 255; aR = np.asarray(lR.getchannel("A")).astype(float) / 255
        sm = ndimage.gaussian_filter(ndimage.maximum_filter(np.maximum(aL, aR)[::4, ::4], 9), 6)
        sm = np.kron(sm, np.ones((4, 4)))[:H, :W]
        thr = .22 + .25 * smooth((u - .35) / .5)
        memb = np.clip((sm - thr) / .06, 0, 1) * (1 - smooth((u - .72) / .25))
        # solo el puente entre los dos (no un halo alrededor): fuera de sus siluetas y al medio
        sil = ndimage.binary_fill_holes(ndimage.binary_dilation(np.maximum(aL, aR)[::4, ::4] > .3, iterations=2))
        sil = np.kron(ndimage.binary_dilation(sil, iterations=1).astype(float), np.ones((4, 4)))[:H, :W]
        bL_, bR_ = lL.getbbox(), lR.getbbox()
        if bL_ and bR_:
            gap0, gap1 = bL_[2] - 20, bR_[0] + 20
            midx = (gap0 + gap1) / 2; half = max(40, (gap1 - gap0) / 2 + 30)
            memb = memb * (1 - sil) * np.clip(1 - np.abs(XX - midx) / half, 0, 1) ** .6
        if memb.max() > 0:
            rim = np.clip(memb - ndimage.uniform_filter(memb, 9) * 1.0, 0, 1) * 3
            col = np.zeros((H, W, 4)); col[..., 0], col[..., 1], col[..., 2] = 226, 243, 233
            col[..., 3] = memb * 200
            rimc = np.array([33, 150, 83.0])
            col[..., :3] = col[..., :3] * (1 - np.clip(rim, 0, 1)[..., None]) + rimc * np.clip(rim, 0, 1)[..., None]
            col[..., 3] = np.maximum(col[..., 3], np.clip(rim, 0, 1) * 230)
            c.alpha_composite(Image.fromarray(col.astype(np.uint8), "RGBA"))
        c.alpha_composite(lL); c.alpha_composite(lR)
        fo = smooth(u / .45)
        put(c, STR, op=(1 - fo) ** 1.5, sx=1 + .10 * fo, sy=1 - .04 * fo)
    elif t < marks["look"][1]:
        b = math.sin(ph("look", t) * math.pi)
        put(c, SL, sx=1 - .01 * b, sy=1 + .02 * b); put(c, SR, sx=1 - .01 * b, sy=1 + .02 * b)
    elif t < marks["prep"][1]:
        q = math.sin(ph("prep", t) * math.pi / 2)
        put(c, SL, sx=1 + .05 * q, sy=1 - .08 * q); put(c, SR, sx=1 + .05 * q, sy=1 - .08 * q)
    elif t < marks["up"][1]:
        u = ease(ph("up", t)); lift = -LIFT * u
        st = 1 + .07 * math.sin(u * math.pi)
        cross = smooth((ph("up", t) - .62) / .38)
        put(c, SL, dx=offL[0] * u, dy=offL[1] * u + lift, op=1 - cross, sy=st)
        put(c, SR, dx=offR[0] * u, dy=offR[1] * u + lift, op=1 - cross, sy=st)
        put(c, FL, dy=lift, op=cross); put(c, FR, dy=lift, op=cross)
    elif t < marks["five"][1]:
        u = ph("five", t); dy = -LIFT - 12 * math.sin(u * math.pi)
        pop = 1 + .03 * math.sin(min(1, u * 3) * math.pi)
        put(c, FL, dy=dy, sx=pop, sy=pop); put(c, FR, dy=dy, sx=pop, sy=pop)
    elif t < marks["down"][1]:
        u = ph("down", t); e = u * u; cross = smooth(u / .38)
        put(c, FL, dy=-LIFT * (1 - e), op=1 - cross); put(c, FR, dy=-LIFT * (1 - e), op=1 - cross)
        put(c, SL, dx=offL[0] * (1 - e), dy=(offL[1] - LIFT) * (1 - e), op=cross, sy=1 + .05 * (1 - u))
        put(c, SR, dx=offR[0] * (1 - e), dy=(offR[1] - LIFT) * (1 - e), op=cross, sy=1 + .05 * (1 - u))
    elif t < marks["land"][1]:
        q = math.sin(ph("land", t) * math.pi)
        put(c, SL, sx=1 + .05 * q, sy=1 - .07 * q); put(c, SR, sx=1 + .05 * q, sy=1 - .07 * q)
    else:
        put(c, STAND)
    c.convert("RGB").save(f"{OUT}/{f:04d}.png")
print(N)
