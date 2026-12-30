#!/usr/bin/env python3
"""Multiplying-balls vertical video with a product ad on top.
Geometry, arm rotation and beat timing were measured frame by frame from the reference clip.
pip install numpy scipy opencv-python-headless pillow   + ffmpeg
usage: python3 balls.py [out.mp4] [seed]"""
import math, random, subprocess, sys, wave, tempfile, os
import numpy as np, cv2
from scipy.spatial import cKDTree
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "book-ad.mp4"
rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 4)
W, H, FPS, DUR = 1080, 1920, 30, 45.1
C = np.array([540.75, 960.75]); R = 439.0; RB = 17.6
RA, TH = 148.5, 16.0                                   # arm circle radius and half-thickness
ARC = math.radians(192)
BEATS = [1.63, 5.83, 9.93, 12.1, 14.23, 16.33, 18.43, 20.53, 22.6, 24.7, 26.8, 28.9, 31.1, 33.2, 35.33, 37.4, 39.43, 41.6, 43.65]
ADD   = [3,    10,   4,    6,    13,    12,    27,    28,    42,   59,   100,  190,  200,  170,  170,   160,  150]
HEX = ["#dcec14", "#b412e8", "#14e87c", "#e83414", "#1c20e0", "#64e814", "#e61490", "#14dce8",
       "#e8b414", "#7414e8", "#14e832", "#e8142c", "#1c6ce8", "#b0e814", "#e414e4", "#14e8b0",
       "#e86414", "#3414e4", "#40e814", "#149ce8"]
COL = [tuple(int(h[i:i+2], 16) for i in (5, 3, 1)) for h in HEX]     # BGR
BLUE = 19

# ------------- sprites -------------
def ball_sprite(col):
    s = 4; r = int(RB+2); n = 2*r*s
    y, x = np.mgrid[0:n, 0:n].astype(np.float32); x = (x+.5)/s - r; y = (y+.5)/s - r
    d = np.hypot(x, y)
    base = np.array(col, np.float32)
    img = np.empty((n, n, 3), np.float32); img[:] = base*.93
    img[np.hypot(x-2.2, y-2.6) < RB*.62] = base*.68          # darker core, pushed down-right
    img[d > RB-2.6] = base*.55                               # rim
    img[(d > RB-5) & (d <= RB-2.6) & (x+y < 0)] = np.minimum(base*1.12+25, 255)
    hl = np.clip(RB*.2 - np.hypot((x+RB*.36)*1.0, y+RB*.4) + .7, 0, 1)
    img += (255-img)*hl[..., None]
    a = (d <= RB).astype(np.float32)
    img *= a[..., None]
    a = cv2.resize(a, (2*r, 2*r), interpolation=cv2.INTER_AREA)[..., None]
    img = cv2.resize(img, (2*r, 2*r), interpolation=cv2.INTER_AREA)
    return img, 1-a
SPR = [ball_sprite(c) for c in COL]

def blit_balls(frame, P, ids):
    r = int(RB+2); d = 2*r
    xy = np.rint(P - r).astype(int)
    for (x, y), k in zip(xy.tolist(), ids.tolist()):
        if 0 <= x <= W-d and 0 <= y <= H-d:
            img, ia = SPR[k]; roi = frame[y:y+d, x:x+d]
            roi[:] = roi*ia + img

fx = lambda p: (int(p[0]*16), int(p[1]*16))
pol = lambda c, r, a: c + r*np.array([math.cos(a), math.sin(a)])

def font(size):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]:
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)

def gear(img, a):
    pts = []
    for k in range(18):
        for off, rad in ((0, 43), (.14, 53), (.45, 53), (.6, 43)):
            pts.append(fx(pol(C, rad, a + (k+off)*2*math.pi/18)))
    cv2.fillPoly(img, [np.array(pts)], (208, 201, 196), cv2.LINE_AA, 4)
    cv2.polylines(img, [np.array(pts)], True, (120, 112, 108), 2, cv2.LINE_AA, 4)
    for k in range(6):
        cv2.circle(img, fx(pol(C, 30, a + k*math.pi/3)), int(6.5*16), (52, 46, 44), -1, cv2.LINE_AA, 4)
    cv2.circle(img, fx(C), 17*16, (150, 143, 138), -1, cv2.LINE_AA, 4)
    cv2.circle(img, fx(C), 17*16, (100, 94, 90), 2, cv2.LINE_AA, 4)
    cv2.circle(img, fx(C), 8*16, (62, 56, 52), -1, cv2.LINE_AA, 4)

def arms(f):
    """(circle-centre direction, sweep sign, angular speed rad/frame) of both arms at frame f"""
    a = math.radians(253.87 - 2.3874*f); b = math.radians(84.88 + 3.3423*f)
    return [(a, -1, math.radians(-2.3874)), (b, +1, math.radians(3.3423))]

def arc_points(th, sgn, n=80, r=RA):
    cc = pol(C, RA, th); a0 = th + math.pi
    return np.array([pol(cc, r, a0 + sgn*ARC*i/(n-1)) for i in range(n)])

def glyphs():
    out = []
    for ch in "BRITAL":
        im = Image.new("L", (40, 40), 0); ImageDraw.Draw(im).text((20, 20), ch, 255, font(27), anchor="mm")
        out.append(im)
    return out
GLYPHS = glyphs()

def draw_arm(img, th, sgn, label):
    line = lambda r, col, w: cv2.polylines(img, [np.int32(arc_points(th, sgn, r=r)*16)], False, col, w, cv2.LINE_AA, 4)
    cc = pol(C, RA, th); a0 = th + math.pi; tip = pol(cc, RA, a0 + sgn*ARC)
    for col, w in (((92, 84, 80), int(TH*2)+3), ((139, 131, 128), int(TH*2)-2)):
        line(RA, col, w); cv2.circle(img, fx(tip), int(w/2*16), col, -1, cv2.LINE_AA, 4)
    line(RA+TH-4, (182, 176, 172), 3)
    for k in range(1, 9):
        cv2.circle(img, fx(pol(cc, RA, a0 + sgn*ARC*(k/9+.05))), 3*16, (62, 56, 54), -1, cv2.LINE_AA, 4)
    if not label: return
    for i, g in enumerate(GLYPHS):                       # brand letters bent along the arm
        a = a0 + sgn*(.46 + i*.135)
        pos = pol(cc, RA, a); rot = -(math.degrees(a) + 90*sgn)
        m = np.array(g.rotate(rot, resample=Image.BICUBIC), np.float32)[..., None]/255
        x, y = int(pos[0]-20), int(pos[1]-20)
        if 0 <= x < W-40 and 0 <= y < H-40:
            roi = img[y:y+40, x:x+40]; roi[:] = roi*(1-m) + np.array((58, 50, 46))*m

# ------------- ad card (top) -------------
def ad_card():
    cw, ch = 1020, 440
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, cw-1, ch-1), 36, fill=(20, 18, 34, 255), outline=(255, 208, 60, 255), width=6)
    cov = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "book-cover.jpg")).convert("RGB")
    cov = cov.crop((0, 150, 900, 870)).resize((500, 400), Image.LANCZOS)
    mask = Image.new("L", cov.size, 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, 499, 399), 24, fill=255)
    im.paste(cov, (24, 20), mask)
    x = 772
    def t(y, s, size, col): d.text((x, y), s, col, font(size), anchor="mm")
    t(52, "DRAW IT.", 62, (255, 255, 255)); t(118, "COLOR IT.", 62, (255, 208, 60))
    t(185, "3 printable books", 36, (230, 228, 245)); t(228, "129 pages (PDF)", 36, (230, 228, 245))
    d.rounded_rectangle((x-190, 262, x+190, 350), 44, fill=(255, 208, 60))
    t(307, "ONLY $9", 56, (20, 18, 34))
    t(392, "GET IT: LINK IN BIO", 33, (255, 255, 255))
    return im

CARD = ad_card()
def card_layer(scale):
    im = CARD if scale == 1 else CARD.resize((int(1020*scale), int(440*scale)), Image.BICUBIC)
    a = np.array(im)
    return a[..., 2::-1].astype(np.float32), a[..., 3:].astype(np.float32)/255

def overlay(frame, layer, cx, cy):
    img, a = layer; h, w = a.shape[:2]; x, y = int(cx-w/2), int(cy-h/2)
    roi = frame[y:y+h, x:x+w]; roi[:] = roi*(1-a) + img*a

# ------------- physics + render -------------
P = np.array([pol(C, 75, math.radians(188))]); V = np.array([[-.4, .2]]); K = np.array([BLUE]); FREE = np.array([False])

def add(pos, vel, col, free=False):
    global P, V, K, FREE
    P = np.vstack([P, pos]); V = np.vstack([V, vel]); K = np.concatenate([K, np.full(len(pos), col)])
    FREE = np.concatenate([FREE, np.full(len(pos), free)])

def cluster(center, n, gap=2.02):
    """tight hexagonal blob of n balls"""
    k = int(math.sqrt(n))+3
    g = np.array([[(i + (j % 2)*.5)*gap*RB, j*gap*.866*RB] for j in range(-k, k) for i in range(-k, k)])
    return center + g[np.argsort((g*g).sum(1))[:n]]

def separate():
    global P, V
    pairs = cKDTree(P).query_pairs(2*RB, output_type="ndarray")
    if not len(pairs): return
    i, j = pairs[:, 0], pairs[:, 1]
    d = P[j]-P[i]; dist = np.sqrt((d*d).sum(1)) + 1e-6; u = d/dist[:, None]
    stiff = .25 if len(P) < 500 else .3                 # once full, balls may overlap like the original
    push = u*((2*RB-dist)*stiff)[:, None]
    rel = ((V[i]-V[j])*u).sum(1); imp = u*(np.maximum(rel, 0)*(.5 if len(P) < 500 else .2))[:, None]
    for ax in (0, 1):
        P[:, ax] += np.bincount(j, push[:, ax], len(P)) - np.bincount(i, push[:, ax], len(P))
        V[:, ax] += np.bincount(j, imp[:, ax], len(P)) - np.bincount(i, imp[:, ax], len(P))

def bounce(m, n, vw, e=.9):
    """reflect balls m off a surface with normal n moving at velocity vw"""
    rel = V[m]-vw; vn = (rel*n).sum(1)
    V[m] -= n*((1+e)*np.minimum(vn, 0))[:, None]

def walls(f, open_):
    global P
    if not open_:
        d = P-C; r = np.sqrt((d*d).sum(1)); m = np.where(r > R-RB-2)[0]
        u = d[m]/r[m, None]; P[m] = C + u*(R-RB-2); bounce(m, -u, 0, 1.0)
    for th, sgn, om in arms(f):
        cc = pol(C, RA, th); d = P-cc; r = np.sqrt((d*d).sum(1)) + 1e-6
        ang = np.mod(sgn*(np.arctan2(d[:, 1], d[:, 0]) - th - math.pi), 2*math.pi)
        m = np.where((np.abs(r-RA) < RB+TH) & (ang < ARC) & ~FREE)[0]
        side = np.where(r[m] > RA, 1.0, -1.0); n = d[m]/r[m, None]*side[:, None]
        P[m] = cc + d[m]/r[m, None]*(RA + side*(RB+TH))[:, None]
        rel = P[m]-C; vw = om*np.c_[-rel[:, 1], rel[:, 0]]
        bounce(m, n, vw)
        tip = pol(cc, RA, th + math.pi + sgn*ARC)         # round end of the arm
        d = P-tip; r = np.sqrt((d*d).sum(1)) + 1e-6; m = np.where((r < RB+TH) & ~FREE)[0]
        n = d[m]/r[m, None]; P[m] = tip + n*(RB+TH)
        rt = tip-C; bounce(m, n, om*np.array([-rt[1], rt[0]]))
    d = P-C; r = np.sqrt((d*d).sum(1)) + 1e-6; m = np.where((r < 48+RB) & ~FREE)[0]
    n = d[m]/r[m, None]; P[m] = C + n*(48+RB); bounce(m, n, 0, 1.0)

def main(video):
    global P, V, K, FREE
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    beat = 0; flash = []; open_ = False
    static = card_layer(1)
    for f in range(int(DUR*FPS)):
        t = f/FPS
        if beat < len(BEATS) and f >= round(BEATS[beat]*FPS):
            col = beat
            if beat < len(ADD):
                n = ADD[beat]
                inside = np.where(np.linalg.norm(P-C, axis=1) < R-4*RB)[0]
                par = 0 if beat == 0 else int(rng.choice(inside))
                at, vel = P[par].copy(), V[par].copy()
                if np.linalg.norm(at-C) > R-110: at = C + (at-C)*(R-110)/np.linalg.norm(at-C)
                sp = np.linalg.norm(vel)
                vel = vel/sp*9 if sp > 1 else np.array([-8.5, -2.5])
                if len(P) >= 450:                          # full circle: the new colour takes over a big area
                    near = np.argsort(((P-at)**2).sum(1))[:int(min(len(P)*.5, 430))]
                    K[near] = col
                    d = P[near]-at; V[near] += d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*5
                else:
                    near = np.argsort(((P-at)**2).sum(1))[:max(1, len(P)//5)]
                    K[near] = col
                pos = cluster(at, n, 2.02 if len(P) < 450 else 1.2)
                add(pos, vel + (pos-at)*.012 + rng.normal(0, .25, pos.shape), col)
                flash.append([at, COL[col], 1.0])
            elif beat == 17:                               # break-out: balls flood the whole screen
                open_ = True; FREE[:] = True
                d = P-C; V[:] = d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*16
                gx, gy = np.meshgrid(np.arange(10, W, 27.0), np.arange(10, H, 27.0))
                pos = np.c_[gx.ravel(), gy.ravel()] + rng.uniform(-13, 13, (gx.size, 2))
                pos = pos[np.linalg.norm(pos-C, axis=1) > R*.9]
                add(pos[rng.permutation(len(pos))], rng.normal(0, 3, pos.shape), 17, True)
                lower = (P[:, 1] + 200*np.sin((P[:, 0]-200)/190) > C[1]+60)
                K[:] = np.where(lower, 16, 17)
                flash.append([C, COL[17], 1.0])
            elif beat == 18:                               # the rest flies off, a green mass drops
                d = P-C; V[:] = d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*rng.uniform(8, 22, (len(P), 1))
                V[:, 1] += 2
                pos = cluster(C + [0, 470], 800, 1.55)
                add(pos, (pos - (C + [0, 470]))*.012 + [0, 4], 18, True)
                flash.append([C + [0, 470], COL[18], 1.0])
            beat += 1
        sub = 4 if len(P) < 500 else 2
        for _ in range(sub):
            P += V/sub
            if not open_: walls(f, False)
            separate()
        if not open_:
            walls(f, False)
            sp = np.linalg.norm(V, axis=1) + 1e-6
            target = 9.0 if len(P) < 150 else (6.0 if len(P) < 450 else 2.0)
            V *= (np.clip(sp + (target-sp)*(.035 if len(P) < 450 else .1), 0, 17 if len(P) < 450 else 8)/sp)[:, None]
        else:
            green = K == 18
            V[green, 1] += .55; V[green] *= .97
            V[~green] *= .995
            keep = (P[:, 0] > -40) & (P[:, 0] < W+40) & (P[:, 1] > -40) & ((P[:, 1] < H+40) | green)
            P, V, K, FREE = P[keep], V[keep], K[keep], FREE[keep]

        img = np.zeros((H, W, 3), np.uint8)
        blit_balls(img, P, K)
        if not open_:
            cv2.circle(img, fx(C), int(R*16), (255, 255, 255), 6, cv2.LINE_AA, 4)
        for fl in flash:
            at, col, life = fl; lay = img.copy(); grow = 1-life
            for k in range(3):                             # soft ripple rings
                cv2.circle(lay, fx(at), int((45 + grow*170 + k*16)*16), tuple(int(c*.75) for c in col), 9, cv2.LINE_AA, 4)
            img = cv2.addWeighted(lay, life*.5, img, 1-life*.5, 0)
            if life > .5:
                rad = int(30 + grow*55)
                cv2.circle(img, fx(at), rad*16, col, -1, cv2.LINE_AA, 4)
                cv2.circle(img, fx(at), rad*16, (255, 255, 255), 8, cv2.LINE_AA, 4)
            fl[2] -= .11
        flash[:] = [x for x in flash if x[2] > 0]
        for i, (th, sgn, _) in enumerate(arms(f)): draw_arm(img, th, sgn, i == 1)
        gear(img, math.radians(f*2.0))
        since = min([t-b for b in BEATS if t >= b], default=9)
        sc = 1 + .02*max(0, 1-since/.25)
        overlay(img, static if sc == 1 else card_layer(sc), 540, 275)
        ff.stdin.write(img.tobytes())
    ff.stdin.close(); assert ff.wait() == 0

# ------------- sound (synthesised) -------------
def audio(path):
    sr = 44100; out = np.zeros(int(DUR*sr))
    def put(t, s, g):
        i = max(0, int(t*sr)); n = min(len(s), len(out)-i)
        if n > 0: out[i:i+n] += s[:n]*g
    tt = lambda d: np.arange(int(d*sr))/sr
    x = tt(.05); tick = np.sin(2*np.pi*2200*x)*np.exp(-x*90) + .5*np.sin(2*np.pi*900*x)*np.exp(-x*70)
    for k in np.arange(0, DUR, .525): put(k, tick, .16)
    for i, b in enumerate(BEATS):
        s = .5 + .5*i/len(BEATS)
        x = tt(.6); noise = np.convolve(rng.standard_normal(len(x)), np.ones(12)/12, "same")
        put(b-.6, noise*(x/.6)**3, .5*s)                                              # riser
        x = tt(.55)
        f = 90 + 260*np.exp(-x*14); put(b, np.sin(2*np.pi*np.cumsum(f)/sr)*np.exp(-x*7), .6*s)   # thump
        put(b+.02, np.sin(2*np.pi*(520+40*(i % 5))*x)*np.exp(-x*16), .3*s)            # pop
        put(b, rng.standard_normal(len(x))*np.exp(-x*11), .16*s)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.tanh(out)*30000).astype(np.int16).tobytes())

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        v, a = os.path.join(d, "v.mp4"), os.path.join(d, "a.wav")
        main(v); audio(a)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", v, "-i", a, "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5",
            "-ar", "44100", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", OUT], check=True)
    print("done:", OUT)
