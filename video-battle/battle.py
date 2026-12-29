#!/usr/bin/env python3
"""String-battle video generator (9:16, with sound).
pip install numpy opencv-python-headless pillow   + ffmpeg
usage: python3 battle.py config.json"""
import json, math, random, subprocess, sys, wave, os, tempfile
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, features

C = dict(players=[{"flag": "morocco", "color": "#2ee67a"},
                  {"flag": "france", "color": "#4a8cff"},
                  {"flag": "spain", "color": "#ffc93c"}],   # "flag": name above, or a PNG/JPG path
         outro_title="اسم صفحتك هنا", outro_logo=None, font=None,
         out="battle.mp4", seed=1, min_s=40, max_s=55, winner=None,
         speed=16.0, start_lines=30)
if len(sys.argv) > 1: C.update(json.load(open(sys.argv[1], encoding="utf-8")))

W, H, FPS = 1080, 1920, 30
CX, CY, R, BR = 540.0, 870.0, 426.0, 48.0
GOLD = (60, 190, 245)                                   # BGR
bgr = lambda h: tuple(int(h[i:i+2], 16) for i in (5, 3, 1))

# ---------------- simulation ----------------
def seg_dist(p, a, b):
    ab = b - a; t = max(0, min(1, float((p-a) @ ab) / (float(ab @ ab) + 1e-9)))
    return np.linalg.norm(p - a - ab*t), a + ab*t

def simulate(seed):
    rng = random.Random(seed); n = len(C["players"]); P = []
    for i in range(n):
        a = -math.pi/2 + i*2*math.pi/n
        pos = np.array([CX + math.cos(a)*170, CY + math.sin(a)*170])
        d = a + rng.uniform(-.6, .6)
        v = np.array([math.cos(d), math.sin(d)]) * C["speed"]
        span = 2*math.pi/n*.62
        lines = [CX + 1j*0 for _ in range(0)]
        for k in range(C["start_lines"]):
            t = a - span/2 + span*k/(C["start_lines"]-1)
            lines.append(np.array([CX + math.cos(t)*R, CY + math.sin(t)*R]))
        P.append(dict(p=pos, v=v, L=lines, alive=True, dead_at=None))
    frames, events = [], []
    for f in range(int(C["max_s"]*FPS) + 1):
        ev = []
        for _ in range(4):                              # sub-steps
            alive = [i for i in range(n) if P[i]["alive"]]
            for i in alive:
                q = P[i]; q["p"] = q["p"] + q["v"]/4
                d = q["p"] - [CX, CY]; dist = np.linalg.norm(d)
                if dist > R - BR:
                    u = d/dist
                    if q["v"] @ u > 0:
                        v = q["v"] - 2*(q["v"] @ u)*u
                        j = rng.uniform(-.22, .22); c, s = math.cos(j), math.sin(j)
                        q["v"] = np.array([c*v[0]-s*v[1], s*v[0]+c*v[1]])
                        q["p"] = np.array([CX, CY]) + u*(R-BR)
                        a = np.array([CX, CY]) + u*R
                        q["L"].append(a); ev.append(("wall", i, math.atan2(u[1], u[0])))
            for x, i in enumerate(alive):
                for j in alive[x+1:]:
                    a, b = P[i], P[j]; d = b["p"]-a["p"]; dist = np.linalg.norm(d)
                    if 0 < dist < 2*BR:
                        u = d/dist; rel = (a["v"]-b["v"]) @ u
                        if rel > 0:
                            a["v"] = a["v"]-rel*u; b["v"] = b["v"]+rel*u
                            ev.append(("hit", i, tuple((a["p"]+b["p"])/2)))
            for i in alive:
                for j in alive:
                    if i == j or f < 20: continue
                    keep = []
                    for an in P[i]["L"]:
                        dist, pt = seg_dist(P[j]["p"], P[i]["p"], an)
                        if dist < BR*.8: ev.append(("cut", i, (P[i]["p"].copy(), an, pt)))
                        else: keep.append(an)
                    P[i]["L"] = keep
            for i in alive:
                if not P[i]["L"] and sum(p["alive"] for p in P) > 1:
                    P[i]["alive"] = False; P[i]["dead_at"] = f; ev.append(("dead", i, None))
        frames.append([(q["p"].copy(), list(q["L"]), q["alive"], q["dead_at"]) for q in P])
        events.append(ev)
        left = [i for i in range(n) if P[i]["alive"]]
        if len(left) == 1: return frames, events, left[0], f
    return None

def find_match():
    for s in range(C["seed"], C["seed"] + 600):
        r = simulate(s)
        if r and r[3] >= C["min_s"]*FPS and (C["winner"] is None or r[2] == C["winner"]):
            print(f"seed={s} winner={r[2]} duration={r[3]/FPS:.1f}s"); return r
    sys.exit("no match found: widen min_s/max_s, or change speed / start_lines")

# ---------------- graphics ----------------
def flag(name, S=384):
    im = Image.new("RGB", (S, S), "white"); d = ImageDraw.Draw(im)
    if os.path.isfile(name):
        src = Image.open(name).convert("RGB"); m = min(src.size)
        im = src.crop(((src.width-m)//2, (src.height-m)//2, (src.width+m)//2, (src.height+m)//2)).resize((S, S))
    elif name == "morocco":
        d.rectangle((0, 0, S, S), "#c1272d")
        pt = [(S/2+S*.34*math.cos(-math.pi/2+i*4*math.pi/5), S/2+S*.34*math.sin(-math.pi/2+i*4*math.pi/5)) for i in range(6)]
        d.line(pt, fill="#006233", width=S//20, joint="curve")
    elif name == "france":
        d.rectangle((0, 0, S//3, S), "#0055a4"); d.rectangle((2*S//3, 0, S, S), "#ef4135")
    elif name == "spain":
        d.rectangle((0, 0, S, S), "#aa151b"); d.rectangle((0, S//4, S, 3*S//4), "#f1bf00")
    elif name in ("algeria", "tunisia"):
        k = S/2
        if name == "algeria":
            d.rectangle((0, 0, S//2, S), "#006233")
            d.ellipse((k-.27*S, k-.27*S, k+.27*S, k+.27*S), fill="#d21034")     # crescent
            d.ellipse((k-.13*S, k-.21*S, k+.29*S, k+.21*S), fill="white")
            px, py, sr, ink = k+.09*S, k, .13*S, "#d21034"
            left = im.crop((0, 0, S//2, S)); m = np.array(left)
            m[(m == 255).all(axis=2)] = (0, 98, 51); im.paste(Image.fromarray(m), (0, 0)); d = ImageDraw.Draw(im)
        else:
            d.rectangle((0, 0, S, S), "#e70013")
            d.ellipse((k-.29*S, k-.29*S, k+.29*S, k+.29*S), fill="white")
            d.ellipse((k-.21*S, k-.21*S, k+.21*S, k+.21*S), fill="#e70013")
            d.ellipse((k-.10*S, k-.17*S, k+.24*S, k+.17*S), fill="white")
            px, py, sr, ink = k+.05*S, k, .11*S, "#e70013"
        d.polygon([(px+(sr if i % 2 == 0 else sr*.4)*math.cos(math.pi+i*math.pi/5),
                    py+(sr if i % 2 == 0 else sr*.4)*math.sin(math.pi+i*math.pi/5)) for i in range(10)], fill=ink)
    elif name == "usa":
        for i in range(13): d.rectangle((0, i*S/13, S, (i+1)*S/13), "#b22234" if i % 2 == 0 else "white")
        d.rectangle((0, 0, S*.56, S*7/13), "#3c3b6e")
        for row in range(5):
            for col in range(6):
                x, y = S*(.14+col*.075), S*(.10+row*.095)
                d.ellipse((x-S*.014, y-S*.014, x+S*.014, y+S*.014), fill="white")
    elif name == "russia":
        d.rectangle((0, S//3, S, 2*S//3), "#0039a6"); d.rectangle((0, 2*S//3, S, S), "#d52b1e")
    else: sys.exit(f"unknown flag: {name}")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)

def sprite(img, color, r, ring=5):
    s = int(r*2)+4; big = s*4
    base = np.zeros((big, big, 3), np.uint8); a = np.zeros((big, big), np.uint8); c = (big//2, big//2)
    d = int(r*8); o = (big-d)//2
    base[o:o+d, o:o+d] = cv2.resize(img, (d, d), interpolation=cv2.INTER_AREA)
    cv2.circle(a, c, int(r*4), 255, -1)
    cv2.circle(base, c, int(r*4)-ring*2, color, ring*4)
    return cv2.resize(base, (s, s), interpolation=cv2.INTER_AREA), cv2.resize(a, (s, s), interpolation=cv2.INTER_AREA)/255.

def paste(dst, sp, x, y, alpha=1.0):
    img, a = sp; h, w = a.shape; x0, y0 = int(x-w/2), int(y-h/2)
    xa, ya = max(x0, 0), max(y0, 0); xb, yb = min(x0+w, W), min(y0+h, H)
    if xa >= xb or ya >= yb: return
    m = a[ya-y0:yb-y0, xa-x0:xb-x0, None]*alpha
    roi = dst[ya:yb, xa:xb]
    roi[:] = roi*(1-m) + img[ya-y0:yb-y0, xa-x0:xb-x0]*m

def radial(cx, cy, rad, color):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    k = np.clip(1-np.hypot(x-cx, y-cy)/rad, 0, 1)**1.6
    return k[..., None]*np.array(color, np.float32)

def text_image(txt):
    path = C["font"] or next(p for p in ["/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"] if os.path.exists(p))
    kw = {}
    if features.check("raqm"): kw["direction"] = "rtl" if any("\u0600" <= c <= "\u06ff" for c in txt) else "ltr"
    else:
        try:
            import arabic_reshaper; from bidi.algorithm import get_display
            txt = get_display(arabic_reshaper.reshape(txt))
        except ImportError: print("Arabic needs: pip install arabic-reshaper python-bidi")
    font = ImageFont.truetype(path, 62)
    im = Image.new("L", (W, 140)); ImageDraw.Draw(im).text((W/2, 70), txt, 255, font, anchor="mm", **kw)
    return np.array(im)/255.

SH = 4; fx = lambda p: (int(p[0]*16), int(p[1]*16))
def line(img, a, b, col, th=2): cv2.line(img, fx(a), fx(b), col, th, cv2.LINE_AA, SH)

def glow(img, layer):
    small = cv2.resize(layer, (W//4, H//4), interpolation=cv2.INTER_AREA)
    g = cv2.resize(cv2.GaussianBlur(small, (0, 0), 5), (W, H))
    return cv2.add(cv2.add(img, cv2.add(g, g)), layer)

def render(frames, events, winner, end, out):
    cols = [bgr(p["color"]) for p in C["players"]]
    flags = [flag(p["flag"]) for p in C["players"]]
    balls = [sprite(flags[i], cols[i], BR) for i in range(len(cols))]
    bg = np.clip(radial(CX, CY, 900, (28, 10, 62)) + (6, 4, 9), 0, 255).astype(np.uint8)
    inner = np.zeros((H, W), np.uint8); cv2.circle(inner, (int(CX), int(CY)), int(R), 255, -1)
    bg[inner > 0] = (bg[inner > 0]*.75).astype(np.uint8)
    title = text_image(C["outro_title"])
    logo = flag(C["outro_logo"]) if C["outro_logo"] else flags[winner]
    WIN, OUT = int(2.3*FPS), int(3.6*FPS)
    total = end + 1 + WIN + OUT
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    rng = random.Random(7); flashes, broken, sparks, rings = [], [], [], []; shake = 0.0
    conf = [(rng.uniform(0, 2*math.pi), rng.uniform(8, 30), rng.choice(cols+[(255,255,255), GOLD])) for _ in range(160)]
    for f in range(total):
        if f <= end + WIN:
            i_f = min(f, end); state = frames[i_f]
            for kind, i, d in (events[f] if f <= end else []):
                if kind == "wall": flashes.append([d, cols[i], 1.0])
                elif kind == "hit": rings.append([d, 30.0, 1.0, (255,255,255)])
                elif kind == "cut":
                    a, b, pt = d; broken.append([a, b, pt, cols[i], 1.0])
                    for _ in range(3):
                        sparks.append([pt.copy(), np.array([rng.uniform(-7, 7), rng.uniform(-7, 7)]), cols[i], 1.0])
                else:
                    rings.append([tuple(state[i][0]), BR, 1.0, cols[i]]); shake = 14.0
            lay = np.zeros_like(bg)
            cv2.circle(lay, fx((CX, CY)), int(R*16), GOLD, 4, cv2.LINE_AA, SH)
            for i, (p, L, alive, _) in enumerate(state):
                if alive:
                    for an in L: line(lay, p, an, tuple(int(c*.8) for c in cols[i]))
            for x in flashes:
                a = math.degrees(x[0]); col = tuple(int(c*x[2] + g*(1-x[2])) for c, g in zip(x[1], GOLD))
                cv2.ellipse(lay, (int(CX), int(CY)), (int(R), int(R)), 0, a-22, a+22, col, 8, cv2.LINE_AA); x[2] -= .09
            for x in broken:
                a, b, pt, col, t = x; c = tuple(int(v*t) for v in col)
                line(lay, a, a+(pt-a)*t, c); line(lay, b, b+(pt-b)*t, c); x[4] -= .12
            for s in sparks:
                line(lay, s[0], s[0]+s[1], tuple(int(v*s[3]) for v in s[2]), 3); s[0] += s[1]; s[3] -= .07
            for r in rings:
                cv2.circle(lay, fx(r[0]), int(r[1]*16), tuple(int(v*r[2]*.6) for v in r[3]), 3, cv2.LINE_AA, SH)
                r[1] += 22; r[2] -= .07
            flashes[:] = [x for x in flashes if x[2] > 0]; broken[:] = [x for x in broken if x[4] > 0]
            sparks[:] = [x for x in sparks if x[3] > 0]; rings[:] = [x for x in rings if x[2] > 0]
            img = glow(bg.copy(), lay)
            for i, (p, L, alive, dead) in enumerate(state):
                if f > end and i == winner: continue
                if alive: paste(img, balls[i], *p)
                elif f-dead < 18: paste(img, balls[i], *p, alpha=1-(f-dead)/18)
            if f > end:                                   # winner reveal
                t = (f-end)/WIN; e = 1-(1-min(t*2.2, 1))**3
                p = state[winner][0]*(1-e) + np.array([CX, CY])*e
                if t > .35:
                    for k in range(32):
                        a = k*math.pi/16 + t; d = np.array([math.cos(a), math.sin(a)])
                        line(img, p+d*190, p+d*(235+35*(k % 2)), GOLD if k % 2 else cols[winner], 5)
                    q = (t-.35)*FPS*2.3
                    for a, sp, col in conf:
                        x = CX+math.cos(a)*sp*q*.7; y = CY+math.sin(a)*sp*q*.7 + .35*q*q
                        line(img, (x, y), (x+9*math.cos(a+q*.2), y+9*math.sin(a+q*.2)), col, 6)
                paste(img, sprite(flags[winner], cols[winner], BR+120*e, 8), *p)
        else:                                             # outro
            t = (f-end-WIN)/OUT; e = min(t*3.5, 1); e = 1 + 2.7*(e-1)**3 + 1.7*(e-1)**2   # ease-out-back
            img = np.clip(radial(CX, CY-60, 620, (45, 25, 120)) + (6, 4, 9), 0, 255).astype(np.uint8)
            if t > .2:
                for k in range(28):
                    a = k*math.pi/14 + t*.6; d = np.array([math.cos(a), math.sin(a)]); c = np.array([CX, CY-60])
                    line(img, c+d*225, c+d*(255+20*(k % 2)), GOLD, 3)
            paste(img, sprite(logo, GOLD, max(4, 190*e), 10), CX, CY-60)
            al = max(0, min((t-.2)*4, 1)); y = int(CY+230+(1-al)*40)
            m = title[..., None]*al; roi = img[y:y+140]; roi[:] = roi*(1-m) + np.array(GOLD)*m
            if t > .85: img = (img*max(0, (1-t)/.15)).astype(np.uint8)
        if shake > .5:
            M = np.float32([[1, 0, rng.uniform(-shake, shake)], [0, 1, rng.uniform(-shake, shake)]])
            img = cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REPLICATE); shake *= .85
        ff.stdin.write(img.tobytes())
    ff.stdin.close(); assert ff.wait() == 0
    return total, WIN

# ---------------- sound (synthesised, copyright-free) ----------------
def audio(events, end, total, WIN, path):
    sr = 44100; out = np.zeros(int(total/FPS*sr)+sr)
    def add(t, sig, g):
        i = int(t*sr); n = min(len(sig), len(out)-i); out[i:i+n] += sig[:n]*g
    def note(f, dur=.45, dec=9):
        t = np.arange(int(dur*sr))/sr
        return (np.sin(2*np.pi*f*t) + .35*np.sin(2*np.pi*f*4*t)*np.exp(-t*25)) * np.exp(-t*dec) * np.minimum(t*400, 1)
    scale = [262, 294, 330, 392, 440, 523, 587, 659, 784]; k = 0; last = {}
    rng = np.random.default_rng(3)
    for f, ev in enumerate(events):
        t = f/FPS
        for kind, i, _ in ev:
            if last.get(kind) == f: continue
            last[kind] = f
            if kind == "wall": add(t, note(scale[(k*2+i) % len(scale)]), .28); k += 1
            elif kind == "cut": add(t, note(1760 + 220*i, .12, 40), .12)
            elif kind == "hit": add(t, note(130, .2, 20), .3)
            else: add(t, rng.standard_normal(sr//2)*np.linspace(1, 0, sr//2)**3, .18); add(t, note(98, .8, 4), .4)
    te = end/FPS
    for n, f in enumerate([523, 659, 784, 1047]): add(te+.3+n*.11, note(f, 1.4, 3), .25)
    to = (end+WIN)/FPS
    for f in [262, 392, 523, 659]: add(to+.3, note(f, 3.0, 1.3), .18)
    out = out[:int(total/FPS*sr)]; out = np.tanh(out*1.1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out*30000).astype(np.int16).tobytes())

if __name__ == "__main__":
    frames, events, winner, end = find_match()
    with tempfile.TemporaryDirectory() as d:
        v, a = os.path.join(d, "v.mp4"), os.path.join(d, "a.wav")
        total, WIN = render(frames, events, winner, end, v)
        audio(events, end, total, WIN, a)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", v, "-i", a, "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5",
                        "-ar", "44100", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", C["out"]], check=True)
    print("done:", C["out"])
