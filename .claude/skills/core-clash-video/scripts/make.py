#!/usr/bin/env python3
"""Core Clash: original two-team auto-battle video generator (PIL + numpy + ffmpeg)."""
import argparse, math, random, subprocess, wave, os, sys, shutil, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FPS, SR = 30, 44100
WEAPONS = ["VOLLEY", "METEOR", "REPAIR", "LASER"]
WCOL = [(120, 255, 90), (255, 200, 40), (60, 255, 190), (255, 70, 200)]

def font(sz):
    for p in ("/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, int(sz))
    return ImageFont.load_default(int(sz))

def hexpts(x, y, r, rot=math.pi/6):
    return [(x + r*math.cos(rot+i*math.pi/3), y + r*math.sin(rot+i*math.pi/3)) for i in range(6)]

def mul(c, k): return tuple(min(255, int(v*k)) for v in c)

class Game:
    def __init__(s, a):
        s.a = a; s.rng = random.Random(a.seed); s.T = a.duration
        s.W, s.H = (1280, 720) if a.format == "wide" else (720, 1280)
        s.u = 1.0
        s.events = []          # (time, kind) for the soundtrack
        s.names = [a.left, a.right]
        s.col = [tuple(int(h[i:i+2], 16) for i in (0, 2, 4)) for h in (a.left_color.lstrip('#'), a.right_color.lstrip('#'))]
        W, H = s.W, s.H
        if a.format == "wide":
            s.core = [(285, 320), (995, 320)]; s.R = 215
            s.col_x, s.col_w, s.col_y0, s.col_y1 = 540, 200, 120, 520
            s.pit_y = 600
        else:
            s.core = [(190, 400), (530, 400)]; s.R = 155
            s.col_x, s.col_w, s.col_y0, s.col_y1 = 230, 260, 620, 1020
            s.pit_y = 1120
        # hex tile shields
        s.tile = s.R/15
        s.shield = [s.make_shield(t) for t in (0, 1)]
        s.n0 = len(s.shield[0])
        s.hp = [100.0, 100.0]
        s.shots, s.parts, s.beams, s.texts = [], [], [], []
        s.pegs = []
        for row in range(7):
            y = s.col_y0 + 60 + row*(s.col_y1-s.col_y0-130)/6
            off = 0 if row % 2 == 0 else 0.5
            n = 5 if row % 2 == 0 else 4
            for i in range(n):
                s.pegs.append((s.col_x + 30 + (i+off)*(s.col_w-60)/4, y))
        s.orbs = [s.new_orb(t) for t in (0, 1, 0, 1, 0, 1)]
        for i, o in enumerate(s.orbs): o["vy"] = -i*45.0
        s.drones = [dict(x=s.core[t][0], y=40.0, state=0, tx=s.core[t][0], load=0, wait=1.0+t*1.7) for t in (0, 1)]
        s.ore = [[s.rng.uniform(20, W-20), s.rng.uniform(s.pit_y+10, H-8), s.rng.randrange(4), s.rng.uniform(4, 8)] for _ in range(650)]
        s.power = [1, 1]
        s.winner = None; s.win_t = None; s.final = False; s.shake = 0
        s.f_big, s.f_mid, s.f_small = font(64), font(30), font(17)

    def make_shield(s, t):
        cx, cy = s.core[t]; r = s.tile; tiles = []
        for q in range(-20, 21):
            for p in range(-20, 21):
                x = cx + r*math.sqrt(3)*(q + p/2); y = cy + r*1.5*p
                d = math.hypot(x-cx, y-cy)
                if s.R*0.2 < d < s.R:
                    tiles.append([x, y, s.rng.uniform(.75, 1.15)])
        return tiles

    def new_orb(s, t):
        return dict(x=s.col_x + s.col_w/2 + s.rng.uniform(-60, 60), y=s.col_y0+10, vx=s.rng.uniform(-60, 60), vy=0.0, t=t, age=0.0)

    def burst(s, x, y, c, n, sp=220):
        for _ in range(n):
            an, v = s.rng.uniform(0, 6.283), s.rng.uniform(.2, 1)*sp
            s.parts.append([x, y, v*math.cos(an), v*math.sin(an), s.rng.uniform(.25, .9), c])

    def escalate(s, t):
        return 1 + 2.5*(t/s.T)**2

    def fire(s, t, w, now):
        e = 1-t; k = s.escalate(now); cx, cy = s.core[t]; ex, ey = s.core[e]
        base = math.atan2(ey-cy, ex-cx)
        s.texts.append([WEAPONS[w], cx, cy - s.R - 26, 1.1, WCOL[w]])
        if w == 0:
            for i in range(int(14*k*s.power[t])):
                an = base + s.rng.uniform(-.35, .35); v = s.rng.uniform(430, 600)
                s.shots.append(dict(x=cx, y=cy, vx=v*math.cos(an), vy=v*math.sin(an), t=t, r=4, dmg=s.tile*1.25, d=-i*.035))
            s.events.append((now, "volley"))
        elif w == 1:
            v = 330
            s.shots.append(dict(x=cx, y=cy, vx=v*math.cos(base), vy=v*math.sin(base), t=t, r=15, dmg=s.tile*3.0*min(k, 2.0), d=0))
            s.events.append((now, "meteor"))
        elif w == 2:
            have = len(s.shield[t]); want = int(s.n0*.07)
            full = s.make_shield(t); left = {(round(q[0]), round(q[1])) for q in s.shield[t]}
            gone = [q for q in full if (round(q[0]), round(q[1])) not in left]
            s.rng.shuffle(gone)
            if now < s.T*.6: s.shield[t] += gone[:want]
            s.power[t] = min(2.5, s.power[t]+.15); s.events.append((now, "repair"))
        else:
            ang = base + s.rng.uniform(-.25, .25)
            s.beams.append([t, ang, .7, k])
            s.events.append((now, "laser"))

    def damage(s, e, x, y, r, c):
        keep, lost = [], 0
        for q in s.shield[e]:
            if (q[0]-x)**2 + (q[1]-y)**2 < r*r:
                lost += 1
                if lost % 3 == 0: s.burst(q[0], q[1], c, 1, 160)
            else: keep.append(q)
        s.shield[e] = keep
        return lost

    def step(s, now, dt):
        T = s.T
        for n, o in enumerate(s.orbs):
            o["age"] += dt
            if o["age"] > 7: s.orbs[n] = s.new_orb(o["t"]); continue
            o["vy"] += 520*dt; o["x"] += o["vx"]*dt; o["y"] += o["vy"]*dt
            for px, py in s.pegs:
                dx, dy = o["x"]-px, o["y"]-py; d = math.hypot(dx, dy)
                if 0 < d < 13:
                    nx, ny = dx/d, dy/d; vn = o["vx"]*nx + o["vy"]*ny
                    if vn < 0:
                        o["vx"] -= 1.55*vn*nx; o["vy"] -= 1.55*vn*ny; o["vx"] += s.rng.uniform(-25, 25)
                        if vn < -90: s.events.append((now, "tick"))
                    o["x"], o["y"] = px+nx*13, py+ny*13
            lo, hi = s.col_x+9, s.col_x+s.col_w-9
            if o["x"] < lo or o["x"] > hi:
                o["x"] = min(hi, max(lo, o["x"])); o["vx"] *= -.8
            if o["y"] > s.col_y1-34 and s.winner is None:
                w = min(3, int((o["x"]-s.col_x)/(s.col_w/4)))
                if now < T-7: s.fire(o["t"], w, now)
                s.orbs[n] = s.new_orb(o["t"])
        for t, d in enumerate(s.drones):
            cx = s.core[t][0]
            if d["state"] == 0:
                d["wait"] -= dt; d["x"] += (d["tx"]-d["x"])*min(1, 3*dt)
                if d["wait"] <= 0: d["state"] = 1
            elif d["state"] == 1:
                d["y"] += 620*dt
                if d["y"] >= s.pit_y+20: d["state"] = 2; d["load"] = 1; s.events.append((now, "grab"))
            else:
                d["y"] -= 430*dt
                if d["y"] <= 40:
                    d.update(y=40.0, state=0, load=0, wait=s.rng.uniform(3, 6), tx=cx+s.rng.uniform(-s.R*.7, s.R*.7))
                    s.power[t] = min(2.5, s.power[t]+.08)
        for p in s.shots[:]:
            if p["d"] < 0: p["d"] += dt; continue
            p["x"] += p["vx"]*dt; p["y"] += p["vy"]*dt; e = 1-p["t"]
            ex, ey = s.core[e]; dist = math.hypot(p["x"]-ex, p["y"]-ey)
            hit = False
            if dist < s.R+p["r"]:
                if dist < s.R*.2+p["r"]:
                    s.hp[e] -= (p["r"]/4)*1.1*s.escalate(now); hit = True; s.shake = 7
                elif any((q[0]-p["x"])**2+(q[1]-p["y"])**2 < (p["r"]+s.tile)**2 for q in s.shield[e]):
                    s.damage(e, p["x"], p["y"], p["dmg"], s.col[e]); hit = True
                    if p["r"] > 8: s.burst(p["x"], p["y"], s.col[p["t"]], 40, 330); s.shake = 9; s.events.append((now, "boom"))
                    else: s.events.append((now, "hit"))
            if hit or not (-50 < p["x"] < s.W+50 and -50 < p["y"] < s.H+50):
                s.shots.remove(p)
        for b in s.beams[:]:
            t, ang, life, k = b; e = 1-t; cx, cy = s.core[t]; b[2] -= dt
            L = s.beam_len(t, ang)
            x, y = cx+L*math.cos(ang), cy+L*math.sin(ang)
            if L < s.W+s.H-1:
                s.damage(e, x, y, s.tile*1.5, s.col[e]); s.burst(x, y, s.col[t], 2)
                ex, ey = s.core[e]
                if math.hypot(x-ex, y-ey) < s.R*.25: s.hp[e] -= 7*k*dt
            if b[2] <= 0: s.beams.remove(b)
        # finale: the stronger side overloads and finishes the other one
        if now >= T-6.5 and not s.final:
            s.final = True
            sc = [s.hp[i] + 100*len(s.shield[i])/s.n0 for i in (0, 1)]
            s.champ = 0 if sc[0] >= sc[1] else 1
            s.texts.append(["OVERLOAD!", s.W/2, s.col_y0-40, 2.0, s.col[s.champ]]); s.events.append((now, "rise"))
        if s.final and s.winner is None:
            c = s.champ; e = 1-c
            if now >= T-5:
                (cx, cy), (ex, ey) = s.core[c], s.core[e]
                for _ in range(5):
                    an = math.atan2(ey-cy, ex-cx)+s.rng.uniform(-.2, .2)
                    s.shots.append(dict(x=cx, y=cy, vx=760*math.cos(an), vy=760*math.sin(an), t=c, r=5, dmg=s.tile*2, d=0))
                s.shake = 5
        dead = [i for i in (0, 1) if s.hp[i] <= 0]
        if s.final and now >= T-3.5 and s.winner is None: dead = [1-s.champ]
        if not s.final:
            s.hp = [max(8, h) for h in s.hp]     # nobody dies before the finale
        elif s.winner is None and dead:
            e = dead[0]; s.winner = 1-e; s.win_t = now; s.hp[e] = 0
            x, y = s.core[e]
            s.burst(x, y, s.col[e], 500, 700); s.burst(x, y, (255, 255, 255), 150, 400)
            s.shield[e] = []; s.shots = []; s.beams = []; s.shake = 22
            s.events.append((now, "explode"))
        for p in s.parts:
            p[0] += p[2]*dt; p[1] += p[3]*dt; p[2] *= .96; p[3] *= .96; p[4] -= dt
        s.parts = [p for p in s.parts if p[4] > 0][-2500:]
        for x in s.texts: x[3] -= dt; x[2] -= 14*dt
        s.texts = [x for x in s.texts if x[3] > 0]
        s.shake *= .86

    def beam_len(s, t, ang):
        cx, cy = s.core[t]; e = 1-t; ex, ey = s.core[e]; L = s.R*.3
        while L < s.W+s.H:
            x, y = cx+L*math.cos(ang), cy+L*math.sin(ang)
            if (x-ex)**2+(y-ey)**2 < s.R**2:
                if math.hypot(x-ex, y-ey) < s.R*.22 or any((q[0]-x)**2+(q[1]-y)**2 < s.tile**2 for q in s.shield[e]):
                    return L
            if x < 0 or x > s.W or y < 0 or y > s.H: break
            L += s.tile
        return s.W+s.H

    def draw(s, now):
        W, H = s.W, s.H
        img = Image.new("RGB", (W, H), (9, 8, 20)); d = ImageDraw.Draw(img)
        glow = Image.new("RGB", (W, H)); g = ImageDraw.Draw(glow)
        for x in range(0, W, 48): d.line([(x, 0), (x, H)], fill=(18, 17, 36))
        for y in range(0, H, 48): d.line([(0, y), (W, y)], fill=(18, 17, 36))
        # ore pit
        cols = [s.col[0], s.col[1], (255, 215, 70), (120, 130, 170)]
        for x, y, c, r in s.ore:
            d.polygon([(x, y-r), (x+r, y), (x, y+r), (x-r, y)], fill=mul(cols[c], .7))
        d.line([(0, s.pit_y-6), (W, s.pit_y-6)], fill=(70, 70, 110), width=3)
        for t in (0, 1):
            cx, cy = s.core[t]; c = s.col[t]; R = s.R
            d.polygon(hexpts(cx, cy, R+16, 0), outline=mul(c, .5), width=3)
            for x, y, k in s.shield[t]:
                d.polygon(hexpts(x, y, s.tile*.9), fill=mul(c, .42*k))
            alive = s.hp[t] > 0
            if alive:
                pr = R*.14*(1+.08*math.sin(now*7+t*2))
                for dr, k in ((1.5, .25), (1.0, 1.0)):
                    g.polygon(hexpts(cx, cy, pr*dr, now*(1 if t else -1)), fill=mul(c, k))
                d.polygon(hexpts(cx, cy, pr, now*(1 if t else -1)), fill=c, outline=(255, 255, 255), width=3)
            # hp bar + name
            bw = R*1.7; x0 = cx-bw/2; y0 = 58 if s.a.format == "wide" else 150
            d.text((cx, y0-26), s.names[t], font=s.f_mid, fill=c, anchor="mm")
            d.rounded_rectangle([x0, y0, x0+bw, y0+14], 7, fill=(35, 33, 60))
            if s.hp[t] > 0: d.rounded_rectangle([x0, y0, x0+bw*max(.04, s.hp[t]/100), y0+14], 7, fill=c)
            # drone
            dr = s.drones[t]; x, y = dr["x"], dr["y"]
            d.line([(x, 0), (x, y)], fill=mul(c, .55), width=3)
            d.polygon([(x-24, y), (x, y-13), (x+24, y), (x, y+8)], fill=(200, 205, 230), outline=c, width=3)
            for sx in (-1, 1): d.line([(x+sx*18, y+3), (x+sx*24, y+22), (x+sx*9, y+30)], fill=c, width=4)
            if dr["load"]:
                for i in range(7): d.regular_polygon((x-14+i*5, y+22+(i % 3)*5, 5), 4, fill=cols[i % 4])
        # peg column
        x0, x1, y0, y1 = s.col_x, s.col_x+s.col_w, s.col_y0, s.col_y1
        d.rounded_rectangle([x0, y0, x1, y1], 18, fill=(14, 13, 30), outline=(110, 110, 170), width=3)
        for px, py in s.pegs: d.ellipse([px-4, py-4, px+4, py+4], fill=(150, 150, 205))
        sw = s.col_w/4
        for i in range(4):
            d.rectangle([x0+i*sw+3, y1-30, x0+(i+1)*sw-3, y1-5], fill=mul(WCOL[i], .75))
            d.text((x0+(i+.5)*sw, y1-17), WEAPONS[i], font=font(10), fill=(0, 0, 0), anchor="mm")
        for o in s.orbs:
            c = s.col[o["t"]]; x, y = o["x"], o["y"]
            for dd in (d, g): dd.ellipse([x-9, y-9, x+9, y+9], fill=c)
        for t, ang, life, k in s.beams:
            cx, cy = s.core[t]; L = s.beam_len(t, ang); end = (cx+L*math.cos(ang), cy+L*math.sin(ang))
            g.line([(cx, cy), end], fill=s.col[t], width=18); d.line([(cx, cy), end], fill=(255, 255, 255), width=5)
        for p in s.shots:
            if p["d"] < 0: continue
            c = s.col[p["t"]]; x, y, r = p["x"], p["y"], p["r"]
            g.line([(x, y), (x-p["vx"]*.045, y-p["vy"]*.045)], fill=c, width=int(r*1.8))
            d.ellipse([x-r, y-r, x+r, y+r], fill=(255, 255, 255))
        for x, y, vx, vy, life, c in s.parts:
            r = 1+life*3.5
            g.rectangle([x-r, y-r, x+r, y+r], fill=c); d.rectangle([x-r/2, y-r/2, x+r/2, y+r/2], fill=c)
        # bloom
        small = glow.resize((W//4, H//4), Image.BILINEAR)
        a = np.asarray(img, np.float32)
        for rad, k in ((2, 1.0), (7, .9)):
            b = small.filter(ImageFilter.GaussianBlur(rad)).resize((W, H), Image.BILINEAR)
            a += np.asarray(b, np.float32)*k
        a += np.asarray(glow, np.float32)*.5
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)
        for t in (0, 1):
            if s.hp[t] > 0:
                d.text(s.core[t], str(max(1, int(math.ceil(s.hp[t])))), font=s.f_mid, fill=(255, 255, 255), anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
        for txt, x, y, life, c in s.texts:
            d.text((x, y), txt, font=s.f_mid, fill=c, anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
        if now < 3.0:
            yy = s.core[0][1] if s.a.format == "wide" else 250
            d.text((W/2, H*.93 if s.a.format == "wide" else yy), s.a.hook, font=s.f_mid, fill=(255, 235, 90), anchor="mm", stroke_width=5, stroke_fill=(0, 0, 0))
        if s.winner is not None and now-s.win_t > .5:
            y = s.core[0][1]
            d.text((W/2, y-40), s.names[s.winner], font=s.f_big, fill=s.col[s.winner], anchor="mm", stroke_width=7, stroke_fill=(0, 0, 0))
            d.text((W/2, y+32), "WINS!", font=s.f_big, fill=(255, 255, 255), anchor="mm", stroke_width=7, stroke_fill=(0, 0, 0))
        if s.shake > .5:
            off = (int(s.rng.uniform(-s.shake, s.shake)), int(s.rng.uniform(-s.shake, s.shake)))
            moved = Image.new("RGB", (W, H)); moved.paste(img, off); img = moved
        fade = min(1, now*2, (s.T-now)*1.5)
        if fade < 1: img = Image.eval(img, lambda v: int(v*max(0, fade)))
        return img

def soundtrack(events, T, seed, path):
    rng = np.random.default_rng(seed); n = int(T*SR); mix = np.zeros(n+SR)
    def add(t, sig, vol):
        i = int(t*SR)
        if i < n: mix[i:i+len(sig)] += sig[:len(mix)-i]*vol
    def tt(d): return np.arange(int(d*SR))/SR
    def tone(f, d, decay, sq=False):
        x = tt(d); w = np.sin(2*np.pi*f*x)
        return (np.sign(w)*.5 if sq else w)*np.exp(-x*decay)
    def sweep(f0, f1, d, decay):
        x = tt(d); f = f0*(f1/f0)**(x/d)
        return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-x*decay)
    def noise(d, decay):
        x = tt(d); return rng.uniform(-1, 1, len(x))*np.exp(-x*decay)
    bpm = 128; beat = 60/bpm
    kick = sweep(150, 45, .3, 9); hat = np.diff(noise(.06, 70), prepend=0)
    clap = noise(.16, 28)
    roots = [55.0, 43.65, 65.41, 49.0]      # A F C G
    arp = [1, 1.5, 2, 3, 2.378, 3, 4, 3]
    k = 0
    while k*beat/4 < T:
        t = k*beat/4; bar = int(k//16); root = roots[(bar//2) % 4]; calm = t < min(6, T*.12)
        if k % 4 == 0 and not calm: add(t, kick, .75)
        if k % 4 == 2: add(t, hat, .25)
        if k % 8 == 4 and not calm: add(t, clap, .22)
        if k % 4 != 0: add(t, tone(root, beat/4, 6, True), .22)
        if bar % 8 >= 2 or calm: add(t, tone(root*4*arp[k % 8], .14, 18), .13)
        k += 1
    sfx = {"tick": (tone(1800, .03, 90), .06), "volley": (sweep(900, 250, .25, 12), .18),
           "meteor": (sweep(200, 60, .5, 5), .4), "laser": (sweep(1500, 700, .7, 2)*np.sign(np.sin(2*np.pi*30*tt(.7))), .14),
           "repair": (sweep(400, 1200, .3, 7), .16), "hit": (noise(.05, 80), .09), "boom": (noise(.5, 9)+sweep(100, 35, .5, 6), .3),
           "grab": (tone(320, .1, 30, True), .1), "rise": (sweep(150, 2400, 1.5, 0)*np.linspace(0, 1, int(1.5*SR)), .25),
           "explode": (noise(2.2, 2)+sweep(90, 25, 2.2, 1.8), .8)}
    last = {}
    for t, kind in events:
        if t-last.get(kind, -9) < .06: continue
        last[kind] = t; sig, vol = sfx[kind]; add(t, sig, vol)
    mix = np.tanh(mix[:n]*1.1)*.9
    f = int(.6*SR); mix[-f:] *= np.linspace(1, 0, f)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix*32767).astype(np.int16).tobytes())

def main():
    p = argparse.ArgumentParser()
    p.add_argument("-o", "--out", default="core-clash.mp4")
    p.add_argument("--duration", type=float, default=60)
    p.add_argument("--format", choices=["wide", "reel"], default="wide")
    p.add_argument("--left", default="EMBER"); p.add_argument("--right", default="VOLT")
    p.add_argument("--left-color", default="#ff7a1a"); p.add_argument("--right-color", default="#9b5cff")
    p.add_argument("--hook", default="PICK YOUR SIDE!")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--stills", help="comma separated seconds: save PNGs instead of a video")
    a = p.parse_args()
    if a.duration < 20: sys.exit("duration must be at least 20 seconds")
    if not a.stills and not shutil.which("ffmpeg"): sys.exit("ffmpeg not found")
    s = Game(a); frames = int(a.duration*FPS)
    stills = [int(float(x)*FPS) for x in a.stills.split(",")] if a.stills else None
    tmp = tempfile.mkdtemp(); video = os.path.join(tmp, "v.mp4"); wav = os.path.join(tmp, "a.wav")
    if not stills:
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{s.W}x{s.H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    for i in range(frames):
        for j in range(2): s.step((i+j/2)/FPS, .5/FPS)
        if stills:
            if i in stills: s.draw(i/FPS).save(f"{os.path.splitext(a.out)[0]}_{i//FPS}s.png")
        else:
            enc.stdin.write(s.draw(i/FPS).tobytes())
    if not stills:
        enc.stdin.close()
        if enc.wait(): sys.exit("ffmpeg failed")
        soundtrack(s.events, a.duration, a.seed, wav)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", a.out], check=True)
    shutil.rmtree(tmp)
    print("winner:", s.names[s.winner] if s.winner is not None else None, "| time:", s.win_t)

if __name__ == "__main__":
    main()
