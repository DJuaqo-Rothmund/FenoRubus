"""Intro de AeonCrop: logo con letras -> salen las letras -> torbellino (desfusión) -> Crono y
Kairo salen en espiral -> saludan, saltan, chocan las manos -> espiral de vuelta -> logo."""
import sys, os, math
import numpy as np
from PIL import Image
from scipy import ndimage

S = sys.argv[1]; OUT = S + "/video_out/frames4"
os.makedirs(OUT, exist_ok=True)
W, H, FPS = 1920, 1080, 60
WHITE = (255, 255, 255, 255)

def ease(t): t = min(1, max(0, t)); return 1 - (1 - t) ** 3
def ease_in(t): t = min(1, max(0, t)); return t ** 3
def smooth(t): t = min(1, max(0, t)); return t * t * (3 - 2 * t)
def bbox(im): return im.getbbox()

# ---- logo: marca y letras por separado
full = Image.open(S + "/video_in/logo_full.png").convert("RGBA")
MARK = full.crop((0, 0, full.width, 1096)); MARK = MARK.crop(MARK.getbbox())
TEXT = full.crop((0, 1150, full.width, full.height)); TEXT = TEXT.crop(TEXT.getbbox())
k = 640 / MARK.height
MARK = MARK.resize((int(MARK.width * k), int(MARK.height * k)), Image.LANCZOS)
TEXT = TEXT.resize((int(TEXT.width * k), int(TEXT.height * k)), Image.LANCZOS)
GAP = int(60 * k)
blockh = MARK.height + GAP + TEXT.height
mark_y = (H - blockh) // 2; text_y = mark_y + MARK.height + GAP
CX, CY0 = W / 2, mark_y + MARK.height / 2          # centro de la marca con letras
CY1 = H / 2 + 20                                   # centro sin letras (más grande)
MA = np.asarray(MARK).astype(float)
mh, mw = MA.shape[:2]
yy, xx = np.mgrid[0:mh, 0:mw]
dxm, dym = xx - mw / 2, yy - mh / 2
rr = np.hypot(dxm, dym); th = np.arctan2(dym, dxm); RMAX = rr.max()

def twirl(strength, pinch=0.0):
    """Remolino: gira más al centro que al borde (y opcionalmente lo chupa hacia adentro)."""
    if strength == 0 and pinch == 0:
        return MARK
    f = np.clip(1 - rr / RMAX, 0, 1) ** 1.6
    a = th - strength * f
    r2 = rr * (1 + pinch * f)
    sx = mw / 2 + r2 * np.cos(a); sy = mh / 2 + r2 * np.sin(a)
    out = np.zeros_like(MA)
    for ch in range(4):
        out[..., ch] = ndimage.map_coordinates(MA[..., ch], [sy, sx], order=1, mode="constant", cval=0)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")

def place(canvas, im, cx, cy, scale=1.0, op=1.0, rot=0.0):
    if op <= 0 or scale <= 0.01: return
    if scale != 1:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    if op < 1:
        im = im.copy(); im.putalpha(Image.eval(im.getchannel("A"), lambda v: int(v * op)))
    comp(canvas, im, cx - im.width / 2, cy - im.height / 2)

# ---- personajes (poses de Flow)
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
    kk = .84
    im = im.resize((int(W * kk), int(H * kk)), Image.LANCZOS)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0)); out.alpha_composite(im, ((W - im.width) // 2, H - im.height - 40))
    return out

def split_pose(im):
    al = np.asarray(im)[..., 3].astype(float)
    mid = W // 2
    cols = al[:, mid - 140: mid + 140].sum(0)
    x = mid - 140 + int(np.argmin(cols))
    L, R = im.crop((0, 0, x, H)), im.crop((x, 0, W, H))
    return (L.crop(L.getbbox()), (L.getbbox()[0], L.getbbox()[1])), (R.crop(R.getbbox()), (x + R.getbbox()[0], R.getbbox()[1]))

(SL, pSL), (SR, pSR) = split_pose(load_pose(S + "/video_in/parados.webp"))
(FL, pFL), (FR, pFR) = split_pose(load_pose(S + "/video_in/highfive.webp"))
def ctr(img, p): return (p[0] + img.width / 2, p[1] + img.height / 2)
cSL, cSR, cFL, cFR = ctr(SL, pSL), ctr(SR, pSR), ctr(FL, pFL), ctr(FR, pFR)

def comp(canvas, im, x, y):
    """Pega aunque quede fuera del cuadro (coordenadas negativas)."""
    x, y = int(round(x)), int(round(y))
    l, t_ = max(0, -x), max(0, -y)
    r, b = min(im.width, W - x), min(im.height, H - y)
    if r <= l or b <= t_: return
    canvas.alpha_composite(im.crop((l, t_, r, b)), (x + l, y + t_))

def body(canvas, img, c, dx=0, dy=0, sx=1, sy=1, op=1, rot=0, spin=False):
    """Personaje centrado en c (+dx,dy), estirado desde los pies."""
    if op <= 0: return
    nw, nh = max(1, int(img.width * sx)), max(1, int(img.height * sy))
    im = img.resize((nw, nh), Image.LANCZOS) if (sx != 1 or sy != 1) else img
    foot_y = c[1] + img.height / 2 + dy
    if spin:                                      # girando en la espiral: alrededor de su centro
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True) if rot else im
        canvas_x = c[0] + dx - im.width / 2; canvas_y = c[1] + dy - im.height / 2
    elif rot:
        pad = Image.new("RGBA", (nw * 2, nh * 2), (0, 0, 0, 0)); pad.alpha_composite(im, (nw // 2, nh))
        im = pad.rotate(rot, resample=Image.BICUBIC, center=(nw, nh * 2 - 1))
        canvas_x = c[0] + dx - nw; canvas_y = foot_y - nh * 2
    else:
        canvas_x = c[0] + dx - nw / 2; canvas_y = foot_y - nh
    if op < 1:
        im = im.copy(); im.putalpha(Image.eval(im.getchannel("A"), lambda v: int(v * op)))
    comp(canvas, im, canvas_x, canvas_y)

T = {"intro": 0.9, "letters": 0.9, "swirl": 1.5, "emerge": 1.5, "greet": 1.4, "prep": 0.3, "up": 0.45,
     "five": 0.6, "down": 0.45, "land": 0.4, "pause": 0.4, "back": 1.5, "unswirl": 1.3, "letin": 0.8, "end": 1.2}
marks = {}; acc = 0
for k_, v in T.items(): marks[k_] = (acc, acc + v); acc += v
total = acc; N = int(total * FPS)
def ph(name, t): a, b = marks[name]; return (t - a) / (b - a)
BIG = 1.22; SW = 9 * math.pi; LIFT = 90
CC = (W / 2, CY1)

def spiral_pos(target, e, turns=1.0, sign=1):
    """De la espiral (centro) a su lugar: e=0 en el centro, e=1 en su sitio."""
    ang = sign * turns * 2 * math.pi * (1 - e)
    vx, vy = target[0] - CC[0], target[1] - CC[1]
    ca, sa = math.cos(ang), math.sin(ang)
    return (CC[0] + (vx * ca - vy * sa) * e, CC[1] + (vx * sa + vy * ca) * e)

for f in range(N):
    t = f / FPS
    c = Image.new("RGBA", (W, H), WHITE)
    if t < marks["intro"][1]:
        op = smooth(t / .35)
        place(c, MARK, CX, CY0, op=op); place(c, TEXT, CX, text_y + TEXT.height / 2, op=op)
    elif t < marks["letters"][1]:
        u = ph("letters", t); e = smooth(u)
        place(c, TEXT, CX, text_y + TEXT.height / 2 + 70 * ease_in(u), op=1 - smooth(u * 1.3))
        place(c, MARK, CX, CY0 + (CY1 - CY0) * e, scale=1 + (BIG - 1) * e)
    elif t < marks["swirl"][1]:
        u = ph("swirl", t)
        st = SW * ease_in(u)
        im = twirl(st, pinch=-.35 * ease_in(u))
        place(c, im, CX, CY1, scale=BIG * (1 - .2 * ease_in(u)), op=1 - .45 * smooth((u - .6) / .4), rot=-200 * ease_in(u))
    elif t < marks["emerge"][1]:
        u = ph("emerge", t)
        # restos del torbellino que se apagan
        place(c, twirl(SW, -.35), CX, CY1, scale=BIG * .8 * (1 - .5 * ease(u)), op=.55 * (1 - smooth(u / .6)), rot=-200 - 220 * u)
        for img, cpos, sign, lag in ((SL, cSL, 1, 0), (SR, cSR, 1, .06)):
            e = ease((u - lag) / (1 - lag))
            px, py = spiral_pos(cpos, e, turns=.75, sign=sign)
            s_ = .15 + .85 * e
            body(c, img, (px, py), sx=s_, sy=s_, op=smooth((u - lag) / .15), rot=(1 - e) * 220 * sign, spin=True)
    elif t < marks["greet"][1]:
        u = ph("greet", t)              # saludan: se inclinan hacia uno y otro lado con saltitos
        w = math.sin(u * math.pi * 2)
        hop = -abs(math.sin(u * math.pi * 2)) * 18
        body(c, SL, cSL, dy=hop, rot=8 * w, sx=1 - .02 * abs(w), sy=1 + .03 * abs(w))
        body(c, SR, cSR, dy=hop, rot=-8 * w, sx=1 - .02 * abs(w), sy=1 + .03 * abs(w))
    elif t < marks["prep"][1]:
        q = math.sin(ph("prep", t) * math.pi / 2)
        body(c, SL, cSL, sx=1 + .05 * q, sy=1 - .08 * q); body(c, SR, cSR, sx=1 + .05 * q, sy=1 - .08 * q)
    elif t < marks["up"][1]:
        u = ph("up", t); e = ease(u); lift = -LIFT * e
        cross = smooth((u - .6) / .4); st = 1 + .07 * math.sin(e * math.pi)
        for S_, F_, cs, cf in ((SL, FL, cSL, cFL), (SR, FR, cSR, cFR)):
            body(c, S_, (cs[0] + (cf[0] - cs[0]) * e, cs[1]), dy=lift, sy=st, op=1 - cross)
            body(c, F_, cf, dy=lift, op=cross)
    elif t < marks["five"][1]:
        u = ph("five", t); dy = -LIFT - 12 * math.sin(u * math.pi)
        pop = 1 + .03 * math.sin(min(1, u * 3) * math.pi)
        body(c, FL, cFL, dy=dy, sx=pop, sy=pop); body(c, FR, cFR, dy=dy, sx=pop, sy=pop)
    elif t < marks["down"][1]:
        u = ph("down", t); e = u * u; cross = smooth(u / .4)
        for S_, F_, cs, cf in ((SL, FL, cSL, cFL), (SR, FR, cSR, cFR)):
            body(c, F_, cf, dy=-LIFT * (1 - e), op=1 - cross)
            body(c, S_, (cf[0] + (cs[0] - cf[0]) * e, cs[1]), dy=-LIFT * (1 - e), op=cross, sy=1 + .05 * (1 - u))
    elif t < marks["land"][1]:
        q = math.sin(ph("land", t) * math.pi)
        body(c, SL, cSL, sx=1 + .05 * q, sy=1 - .07 * q); body(c, SR, cSR, sx=1 + .05 * q, sy=1 - .07 * q)
    elif t < marks["pause"][1]:
        b = math.sin(ph("pause", t) * math.pi)
        body(c, SL, cSL, sy=1 + .02 * b); body(c, SR, cSR, sy=1 + .02 * b)
    elif t < marks["back"][1]:
        u = ph("back", t)                # vuelven girando en espiral al centro
        place(c, twirl(SW, -.35), CX, CY1, scale=BIG * .75 * (.6 + .4 * u), op=smooth((u - .5) / .5) * .6, rot=-360 + 160 * u)
        for img, cpos, lag in ((SL, cSL, 0), (SR, cSR, .06)):
            e = 1 - ease_in((u - lag) / (1 - lag))
            px, py = spiral_pos(cpos, e, turns=.75)
            s_ = .15 + .85 * e
            body(c, img, (px, py), sx=s_, sy=s_, op=1 - smooth((u - .7) / .3), rot=(1 - e) * 220, spin=True)
    elif t < marks["unswirl"][1]:
        u = ph("unswirl", t)             # el torbellino se desenrolla y vuelve el logo
        e = ease(u)
        im = twirl(SW * (1 - e), pinch=-.35 * (1 - e))
        place(c, im, CX, CY1, scale=BIG * (.75 + .25 * e), op=.6 + .4 * smooth(u / .4), rot=-200 * (1 - e))
    elif t < marks["letin"][1]:
        u = ph("letin", t); e = smooth(u)
        place(c, MARK, CX, CY1 + (CY0 - CY1) * e, scale=BIG + (1 - BIG) * e)
        place(c, TEXT, CX, text_y + TEXT.height / 2 + 70 * (1 - ease(u)), op=smooth(u * 1.2))
    else:
        place(c, MARK, CX, CY0); place(c, TEXT, CX, text_y + TEXT.height / 2)
    c.convert("RGB").save(f"{OUT}/{f:04d}.png")
print(N)
