#!/usr/bin/env python3
"""Multiplying-balls vertical video with a product ad on top.
pip install numpy scipy opencv-python-headless pillow   + ffmpeg
usage: python3 balls.py [out.mp4] [seed]"""
import math, random, subprocess, sys, wave, tempfile, os
import numpy as np, cv2
from scipy.spatial import cKDTree
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "book-ad.mp4"
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 4
rng = np.random.default_rng(SEED)
W, H, FPS, DUR = 1080, 1920, 30, 45.0
C = np.array([540.0, 1085.0]); R = 440.0; RB = 14.0
RA, TH = 158.0, 13.0                      # arm circle radius, arm half-thickness
BEATS = [1.7 + 2.16*k for k in range(20)]
ADD = [4, 12, 12, 14, 14, 16, 18, 22, 30, 45, 70, 100, 130, 170, 180, 160, 130]
CAP = 1150
HEX = ["#c8e619", "#a400d8", "#2ee879", "#e0321e", "#2424e0", "#59e61e", "#e0108c", "#1ee6d8",
       "#e6bc10", "#7a10e0", "#22ee3c", "#e01040", "#2a72e8", "#b4ee1c", "#d400d8", "#20f0a0",
       "#e8661a", "#3a14d0", "#4cf01c", "#1e9ae6"]
COL = [tuple(int(h[i:i+2], 16) for i in (5, 3, 1)) for h in HEX]     # BGR
BLUE = 19

# ------------- sprites -------------
def ball_sprite(col):
    s = 4; r = int(RB+1); n = 2*r*s
    y, x = np.mgrid[0:n, 0:n].astype(np.float32); x = (x+.5)/s - r; y = (y+.5)/s - r
    d = np.hypot(x, y)/(RB+.8)
    base = np.array(col, np.float32)
    shade = np.where(d < .62, 1.0, 1.0 - .45*np.clip((d-.62)/.38, 0, 1))
    img = base*shade[..., None]
    img += (base*.35)*(np.hypot(x-1.5, y-2) < RB*.5)[..., None]*.6
    hl = np.clip(1 - np.hypot(x+RB*.33, y+RB*.38)/(RB*.3), 0, 1)
    img += (255-img)*np.clip(hl*2.2, 0, 1)[..., None]
    a = (d <= 1).astype(np.float32)
    size = (2*r, 2*r)
    a = cv2.resize(a, size, interpolation=cv2.INTER_AREA)[..., None]
    img = cv2.resize(np.clip(img, 0, 255)*(d <= 1)[..., None], size, interpolation=cv2.INTER_AREA)
    return img.astype(np.float32), 1-a
SPR = [ball_sprite(c) for c in COL]

def blit_balls(frame, P, ids):
    r = int(RB+1); d = 2*r
    xy = np.rint(P - r).astype(int)
    for (x, y), k in zip(xy.tolist(), ids.tolist()):
        if 0 <= x <= W-d and 0 <= y <= H-d:
            img, ia = SPR[k]; roi = frame[y:y+d, x:x+d]
            roi[:] = roi*ia + img

fx = lambda p: (int(p[0]*16), int(p[1]*16))

def gear(img, a):
    pts = []
    for k in range(16):
        for off, rad in ((0, 38), (.12, 50), (.48, 50), (.6, 38)):
            t = a + (k+off)*2*math.pi/16
            pts.append(fx(C + rad*np.array([math.cos(t), math.sin(t)])))
    cv2.fillPoly(img, [np.array(pts)], (214, 208, 202), cv2.LINE_AA, 4)
    for k in range(6):
        t = a + k*math.pi/3
        cv2.circle(img, fx(C + 22*np.array([math.cos(t), math.sin(t)])), 6*16, (70, 64, 60), -1, cv2.LINE_AA, 4)
    cv2.circle(img, fx(C), 14*16, (150, 143, 138), -1, cv2.LINE_AA, 4)
    cv2.circle(img, fx(C), 8*16, (70, 64, 60), -1, cv2.LINE_AA, 4)

def arm_angles(t):
    base = -2.9 + 1.7*t
    split = 2.6*(1-math.cos(t*.55))/1.0       # arms open and close
    return [base + split*.6, base - split*.6]

GAP = math.radians(48)                        # opening of each loop, next to the hub side
def arm_geom(th):
    cc = C + RA*np.array([math.cos(th), math.sin(th)])
    hub = th + math.pi
    return cc, hub, hub + 2*math.pi - GAP*1.6     # arc from hub round to near the hub

brand = Image.new("RGBA", (130, 30), (0, 0, 0, 0))
def font(size):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]:
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)
ImageDraw.Draw(brand).text((65, 15), "BRITAL", (60, 62, 66, 255), font(21), anchor="mm")

def draw_arm(img, th):
    cc, a0, a1 = arm_geom(th)
    for col, w in (((168, 160, 154), int(TH*2)+3), ((138, 131, 126), int(TH*2)-3)):
        cv2.ellipse(img, (int(cc[0]), int(cc[1])), (int(RA), int(RA)), 0, math.degrees(a0), math.degrees(a1), col, w, cv2.LINE_AA)
        for a in (a0, a1):
            cv2.circle(img, fx(cc + RA*np.array([math.cos(a), math.sin(a)])), int(w/2*16), col, -1, cv2.LINE_AA, 4)
    mid = a0 + (a1-a0)*.62
    pos = cc + RA*np.array([math.cos(mid), math.sin(mid)])
    lab = brand.rotate(-math.degrees(mid)-90 + 180*(math.sin(mid) > 0), expand=True, resample=Image.BICUBIC)
    arr = np.array(lab); h, w = arr.shape[:2]; x, y = int(pos[0]-w/2), int(pos[1]-h/2)
    if 0 <= x < W-w and 0 <= y < H-h:
        a = arr[..., 3:]/255.; roi = img[y:y+h, x:x+w]; roi[:] = roi*(1-a) + arr[..., 2::-1]*a

# ------------- ad card (top) -------------
def ad_card():
    cw, ch = 1020, 500
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, cw-1, ch-1), 36, fill=(20, 18, 34, 255), outline=(255, 208, 60, 255), width=6)
    cov = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "book-cover.jpg")).convert("RGB")
    cov = cov.crop((0, 150, 900, 870)).resize((540, 432), Image.LANCZOS)
    mask = Image.new("L", cov.size, 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, 539, 431), 24, fill=255)
    im.paste(cov, (30, 34), mask)
    x = 792
    def t(y, s, size, col): d.text((x, y), s, col, font(size), anchor="mm")
    t(70, "DRAW IT.", 62, (255, 255, 255)); t(140, "COLOR IT.", 62, (255, 208, 60))
    t(215, "3 printable books", 36, (230, 228, 245)); t(260, "129 pages (PDF)", 36, (230, 228, 245))
    d.rounded_rectangle((x-190, 298, x+190, 390), 46, fill=(255, 208, 60))
    t(345, "ONLY $9", 56, (20, 18, 34))
    t(440, "GET IT: LINK IN BIO", 33, (255, 255, 255))
    return im

CARD = ad_card()
def card_layer(scale):
    im = CARD if scale == 1 else CARD.resize((int(1020*scale), int(500*scale)), Image.BICUBIC)
    a = np.array(im)
    return a[..., 2::-1].astype(np.float32), a[..., 3:].astype(np.float32)/255

def overlay(frame, layer, cx, cy):
    img, a = layer; h, w = a.shape[:2]; x, y = int(cx-w/2), int(cy-h/2)
    roi = frame[y:y+h, x:x+w]; roi[:] = roi*(1-a) + img*a

# ------------- physics + render -------------
P = np.array([[C[0]-60, C[1]+45]]); V = np.array([[4.0, 3.0]]); K = np.array([BLUE]); FREE = np.array([False])

def add(pos, vel, col, free=False):
    global P, V, K, FREE
    P = np.vstack([P, pos]); V = np.vstack([V, vel]); K = np.concatenate([K, np.full(len(pos), col)])
    FREE = np.concatenate([FREE, np.full(len(pos), free)])

def disk(center, radius, n):
    a = rng.uniform(0, 2*math.pi, n); r = radius*np.sqrt(rng.uniform(0, 1, n))
    d = np.c_[np.cos(a), np.sin(a)]
    return center + d*r[:, None], d

def separate(iters):
    global P, V
    for _ in range(iters):
        pairs = cKDTree(P).query_pairs(2*RB, output_type="ndarray")
        if not len(pairs): return
        i, j = pairs[:, 0], pairs[:, 1]
        d = P[j]-P[i]; dist = np.sqrt((d*d).sum(1)) + 1e-6; u = d/dist[:, None]
        push = u*((2*RB-dist)*.35)[:, None]
        rel = ((V[i]-V[j])*u).sum(1); imp = u*(np.maximum(rel, 0)*.45)[:, None]
        for ax in (0, 1):
            P[:, ax] += np.bincount(j, push[:, ax], len(P)) - np.bincount(i, push[:, ax], len(P))
            V[:, ax] += np.bincount(j, imp[:, ax], len(P)) - np.bincount(i, imp[:, ax], len(P))

def walls(t, open_):
    global P, V
    if not open_:
        d = P-C; r = np.sqrt((d*d).sum(1)); m = r > R-RB-3
        u = d[m]/r[m, None]; P[m] = C + u*(R-RB-3)
        vn = (V[m]*u).sum(1); V[m] -= u*(np.maximum(vn, 0)*2.0 + rng.uniform(1.5, 4.5, len(vn))*(vn > -1))[:, None]
    for th in arm_angles(t):
        cc, a0, a1 = arm_geom(th)
        d = P-cc; r = np.sqrt((d*d).sum(1)) + 1e-6
        ang = np.mod(np.arctan2(d[:, 1], d[:, 0]) - a0, 2*math.pi)
        m = (np.abs(r-RA) < RB+TH) & (ang < a1-a0) & ~FREE
        side = np.where(r[m] > RA, 1.0, -1.0); u = d[m]/r[m, None]
        P[m] = cc + u*(RA + side*(RB+TH))[:, None]
        V[m] += u*(side*1.6)[:, None]
    d = P-C; r = np.sqrt((d*d).sum(1)) + 1e-6; m = (r < 50+RB) & ~FREE
    u = d[m]/r[m, None]; P[m] = C + u*(50+RB); V[m] += u*2

def main(video):
    global P, V, K, FREE
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    beat = 0; flash = []; open_ = False
    static = card_layer(1)
    for f in range(int(DUR*FPS)):
        t = f/FPS
        if beat < len(BEATS) and t >= BEATS[beat]:
            col = beat % 19
            cc = arm_geom(arm_angles(t)[beat % 2])[0]
            if beat < len(ADD):
                n = min(ADD[beat], CAP-len(P))
                if len(P) > 500:                      # full circle: a new colour wave takes over
                    near = np.argsort(((P-cc)**2).sum(1))[:int(len(P)*.55)]
                    K[near] = col
                    d = P[near]-cc; V[near] += d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*7
                if n > 0:
                    pos, d = disk(cc, RA*.7, n); add(pos, d*rng.uniform(4, 9, (n, 1)), col)
                flash.append([cc, COL[col], 1.0])
            elif beat == 17:                          # break-out: the circle vanishes, balls flood the screen
                open_ = True; FREE[:] = True
                d = P-C; V[:] = d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*14
                gx, gy = np.meshgrid(np.arange(15, W, 26.0), np.arange(15, H, 26.0))
                pos = np.c_[gx.ravel(), gy.ravel()]
                pos = pos[np.linalg.norm(pos-C, axis=1) > 120] + 0.0
                pos += rng.uniform(-13, 13, pos.shape)
                pos = pos[rng.permutation(len(pos))]
                kk = np.where(pos[:, 1] + 250*np.sin(pos[:, 0]/170) < C[1], 17, 16)
                add(pos[kk == 17], rng.normal(0, 5, ((kk == 17).sum(), 2)), 17, True)
                add(pos[kk == 16], rng.normal(0, 5, ((kk == 16).sum(), 2)), 16, True)
                flash.append([C, COL[17], 1.0])
            elif beat == 18:                          # everything flies away, a green mass drops
                d = P-C; V[:] = d/(np.linalg.norm(d, axis=1)[:, None]+1e-6)*rng.uniform(5, 16, (len(P), 1))
                V[:, 1] += 3
                pos, d = disk(C + [0, 260], 330, 1100); add(pos, d*1.5, 18, True)
                flash.append([C + [0, 200], COL[18], 1.0])
            beat += 1
        for _ in range(2):
            P += V/2
            walls(t, open_)
            separate(1)
        if not open_:
            sp = np.linalg.norm(V, axis=1) + 1e-6
            target = 6.0 if len(P) < 250 else 3.2
            V *= (np.clip(sp + (target-sp)*.04, 0, 11)/sp)[:, None]
            V += rng.normal(0, .35, V.shape)
            walls(t, open_)
        else:
            green = K == 18
            V[green, 1] += .28; V[green] *= .97
            V[~green] *= .992
            keep = (P[:, 0] > -60) & (P[:, 0] < W+60) & (P[:, 1] > -60) & ((P[:, 1] < H+60) | green)
            P, V, K, FREE = P[keep], V[keep], K[keep], FREE[keep]

        img = np.zeros((H, W, 3), np.uint8)
        blit_balls(img, P, K)
        if not open_:
            cv2.circle(img, fx(C), int(R*16), (255, 255, 255), 4, cv2.LINE_AA, 4)
        for fl in flash:
            lay = img.copy(); rad = int(60 + (1-fl[2])*150)
            cv2.circle(lay, (int(fl[0][0]), int(fl[0][1])), rad, fl[1], -1, cv2.LINE_AA)
            cv2.circle(lay, (int(fl[0][0]), int(fl[0][1])), int(rad*.45), (255, 255, 255), 8, cv2.LINE_AA)
            img = cv2.addWeighted(lay, fl[2]*.55, img, 1-fl[2]*.55, 0); fl[2] -= .08
        flash[:] = [x for x in flash if x[2] > 0]
        for th in arm_angles(t): draw_arm(img, th)
        gear(img, t*2.2)
        # advert: stays on top, with a small pulse on every beat
        since = min([t-b for b in BEATS if t >= b], default=9)
        sc = 1 + .025*max(0, 1-since/.25)
        overlay(img, static if sc == 1 else card_layer(sc), 540, 360)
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
    for k in np.arange(0, DUR, .54): put(k, tick, .16)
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
