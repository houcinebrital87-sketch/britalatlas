#!/usr/bin/env python3
"""Marble race with eliminations (original). PIL + numpy + ffmpeg."""
import argparse, math, os, random, shutil, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from make import FPS, font, mul, soundtrack

W, H, R, SUB = 720, 1280, 17, 6
TEAMS = [("RED", (255, 70, 70)), ("BLUE", (60, 140, 255)), ("GREEN", (70, 230, 110)), ("YELLOW", (255, 215, 50)),
         ("PINK", (255, 90, 200)), ("CYAN", (50, 225, 235)), ("ORANGE", (255, 140, 30)), ("PURPLE", (165, 100, 255))]
KINDS = ["pegs", "spinners", "ramps", "bumpers", "sliders", "funnel"]
SEC = 620
ACC = {"pegs": (120, 130, 220), "spinners": (255, 90, 150), "ramps": (80, 220, 200), "bumpers": (255, 180, 60),
       "sliders": (140, 230, 90), "funnel": (190, 120, 255)}

class Race:
    def __init__(s, seed, sections):
        s.rng = random.Random(seed)
        s.segs = [(20, -400, 20, None), (W-20, -400, W-20, None)]
        s.circ, s.spin, s.slide, s.kinds = [], [], [], []
        y, last = 420, None
        for i in range(sections):
            k = s.rng.choice([k for k in KINDS if k != last]); last = k
            s.kinds.append((y, k)); getattr(s, "b_"+k)(y); y += SEC
        s.finish = y + 120
        s.segs = [(a, b, c, s.finish+700 if d is None else d) for a, b, c, d in s.segs]
        order = list(range(8)); s.rng.shuffle(order)
        s.m = [dict(x=80+i*80+s.rng.uniform(-6, 6), y=150.0, vx=0.0, vy=0.0, t=t, alive=True, mark=150.0, stall=0.0) for i, t in enumerate(order)]

    # --- level pieces -------------------------------------------------
    def b_pegs(s, y):
        for row in range(6):
            for i in range(8 if row % 2 == 0 else 7):
                s.circ.append((70 + i*83 + (41 if row % 2 else 0) + s.rng.uniform(-8, 8), y+40+row*90, 9, .55))
    def b_spinners(s, y):
        for row, xs in enumerate([(210, 510), (130, 360, 590), (210, 510)]):
            for x in xs:
                s.spin.append((x, y+80+row*190, 82, s.rng.choice((-1, 1))*s.rng.uniform(1.4, 2.6), s.rng.uniform(0, 3.1)))
    def b_ramps(s, y):
        for i in range(4):
            yy = y+40+i*140
            s.segs.append((20, yy, 520, yy+75) if i % 2 == 0 else (W-20, yy, 200, yy+75))
    def b_bumpers(s, y):
        for row in range(4):
            for i in range(3 if row % 2 else 4):
                s.circ.append((110 + i*167 + (83 if row % 2 else 0) + s.rng.uniform(-20, 20), y+60+row*140, 30, 1.35))
    def b_sliders(s, y):
        for row in range(4):
            s.slide.append((y+60+row*140, 115, s.rng.uniform(1.0, 1.9), s.rng.uniform(0, 6.28)))
    def b_funnel(s, y):
        g = s.rng.uniform(270, 450)
        s.segs += [(20, y+30, g-55, y+300), (W-20, y+30, g+55, y+300)]
        s.spin.append((g, y+420, 90, s.rng.choice((-3.0, 3.0)), 0))
        for x in (110, 610): s.circ.append((x, y+440, 26, 1.3))

    def moving(s, t):
        """segments that move: (x1,y1,x2,y2, cx,cy,omega, vx)"""
        out = []
        for x, y, L, om, ph in s.spin:
            a = ph+om*t; dx, dy = L*math.cos(a), L*math.sin(a)
            out.append((x-dx, y-dy, x+dx, y+dy, x, y, om, 0.0))
        for y, half, sp, ph in s.slide:
            x = W/2 + 260*math.sin(sp*t+ph); v = 260*sp*math.cos(sp*t+ph)
            out.append((x-half, y, x+half, y, x, y, 0.0, v))
        return out

    def step(s, t, dt, events):
        mv = s.moving(t)
        live = [b for b in s.m if b["alive"]]
        for b in live:
            b["vy"] = min(b["vy"]+900*dt, 620)
            b["x"] += b["vx"]*dt; b["y"] += b["vy"]*dt
        for b in live:
            y = b["y"]
            for x1, y1, x2, y2 in s.segs:
                if min(y1, y2)-30 < y < max(y1, y2)+30: s.hit_seg(b, x1, y1, x2, y2, 0, 0, .45, t, events)
            for x1, y1, x2, y2, cx, cy, om, vx in mv:
                if abs(y-cy) < 120: s.hit_seg(b, x1, y1, x2, y2, (cx, cy, om), vx, .55, t, events)
            for cx, cy, r, e in s.circ:
                if abs(y-cy) < r+R: s.bounce(b, cx, cy, r+R, 0, 0, e, t, events)
        for i, a in enumerate(live):
            for b in live[i+1:]:
                dx, dy = b["x"]-a["x"], b["y"]-a["y"]; d = math.hypot(dx, dy)
                if 0 < d < 2*R:
                    nx, ny = dx/d, dy/d; push = (2*R-d)/2
                    a["x"] -= nx*push; a["y"] -= ny*push; b["x"] += nx*push; b["y"] += ny*push
                    rv = (b["vx"]-a["vx"])*nx + (b["vy"]-a["vy"])*ny
                    if rv < 0:
                        j = rv*.9
                        a["vx"] += j*nx; a["vy"] += j*ny; b["vx"] -= j*nx; b["vy"] -= j*ny
        for b in live:
            b["x"] = min(W-20-R, max(20+R, b["x"]))
            b["stall"] += dt
            if b["y"] > b["mark"]+60: b["mark"] = b["y"]; b["stall"] = 0
            if b["stall"] > 2.5:       # unstick a wedged marble
                b["vx"] = s.rng.uniform(-350, 350); b["vy"] = -250; b["stall"] = 0

    def hit_seg(s, b, x1, y1, x2, y2, rot, vx, e, t, events):
        dx, dy = x2-x1, y2-y1
        u = max(0, min(1, ((b["x"]-x1)*dx + (b["y"]-y1)*dy)/(dx*dx+dy*dy)))
        px, py = x1+u*dx, y1+u*dy
        wx, wy = vx, 0
        if rot:
            cx, cy, om = rot; wx += -om*(py-cy); wy = om*(px-cx)
        s.bounce(b, px, py, R+6, wx, wy, e, t, events)

    def bounce(s, b, px, py, rad, wx, wy, e, t, events):
        dx, dy = b["x"]-px, b["y"]-py; d = math.hypot(dx, dy)
        if not 0 < d < rad: return
        nx, ny = dx/d, dy/d; b["x"], b["y"] = px+nx*rad, py+ny*rad
        vn = (b["vx"]-wx)*nx + (b["vy"]-wy)*ny
        if vn < 0:
            b["vx"] -= (1+e)*vn*nx; b["vy"] -= (1+e)*vn*ny
            b["vx"] += s.rng.uniform(-12, 12)
            if vn < -160: events.append((t, "grab" if e > 1 else "tick"))

def simulate(seed, sections, T):
    """Run the whole race. Last place is removed on a timer until two are left."""
    r = Race(seed, sections); events, frames = [], []
    gap = T*.11; next_out = max(6, gap); out_log = []; winner = None; win_t = None
    cam = 0.0
    for f in range(int((T*1.6)*FPS)):
        t = f/FPS
        for k in range(SUB): r.step(t+k/FPS/SUB, 1/FPS/SUB, events)
        live = [b for b in r.m if b["alive"]]
        lead = sorted(live, key=lambda b: -b["y"])
        if winner is None and t >= next_out and len(live) > 2 and lead[0]["y"] < r.finish-700:
            b = lead[-1]; b["alive"] = False; out_log.append((t, b["t"], b["x"], b["y"]))
            events.append((t, "boom")); next_out += gap
        if winner is None and lead[0]["y"] >= r.finish:
            winner, win_t = lead[0]["t"], t; events.append((t, "explode"))
        tgt = min(lead[0]["y"]-H*.55, r.finish-H*.6)
        cam += (tgt-cam)*.12
        frames.append((cam, [(b["x"], b["y"], b["t"], b["alive"]) for b in r.m]))
        if winner is not None:
            for b in r.m:                       # the winner rests on the line
                if b["t"] == winner: b["y"], b["vy"], b["vx"] = r.finish, 0, 0
            if t > win_t+4: break
    return r, frames, events, out_log, winner, win_t

def best_run(seed, T):
    """Pick the level length whose race lasts closest to T seconds."""
    best = None
    n = max(3, int(T/6))
    tried = set()
    for _ in range(8):
        if n in tried: break
        tried.add(n)
        res = simulate(seed, n, T); dur = len(res[1])/FPS
        if res[4] is not None and (best is None or abs(dur-T) < abs(best[0]-T)): best = (dur, res)
        step = round((T-dur)/(dur/n)) if res[4] is not None else -2
        n = max(3, n+(step or (1 if dur < T else -1)))
    if best is None: sys.exit("no finished race for this seed, try another --seed")
    return best

def render(t, i, r, frames, out_log, winner, win_t, trail, hook):
    cam, balls = frames[i]
    img = Image.new("RGB", (W, H), (10, 9, 22)); d = ImageDraw.Draw(img)
    glow = Image.new("RGB", (W, H)); g = ImageDraw.Draw(glow)
    for y in range(int(-cam % 64), H, 64): d.line([(0, y), (W, y)], fill=(20, 18, 40))
    def col_at(y):
        k = [k for yy, k in r.kinds if yy <= y+40]
        return ACC[k[-1]] if k else (130, 130, 180)
    def vis(y, m=200): return -m < y-cam < H+m
    def bar(x1, y1, x2, y2, c):
        for dd, w, cc in ((g, 16, mul(c, .5)), (d, 12, c)):
            dd.line([(x1, y1-cam), (x2, y2-cam)], fill=cc, width=w)
    for x1, y1, x2, y2 in r.segs:
        if x1 == x2: d.line([(x1, 0), (x2, H)], fill=(110, 110, 170), width=6)
        elif vis(y1, 300): bar(x1, y1, x2, y2, col_at(y1))
    for x1, y1, x2, y2, cx, cy, om, vx in r.moving(i/FPS):
        if vis(cy):
            bar(x1, y1, x2, y2, col_at(cy-40))
            if om: d.ellipse([cx-9, cy-cam-9, cx+9, cy-cam+9], fill=(255, 255, 255))
    for cx, cy, rad, e in r.circ:
        if vis(cy):
            c = col_at(cy)
            d.ellipse([cx-rad, cy-cam-rad, cx+rad, cy-cam+rad], fill=mul(c, .45 if e > 1 else .9), outline=c, width=4)
    fy = r.finish-cam
    if -50 < fy < H+50:
        for n in range(36):
            for row in range(2):
                d.rectangle([n*20, fy+R+row*20, n*20+19, fy+R+row*20+19], fill=(235, 235, 235) if (n+row) % 2 else (30, 30, 30))
    for x, y, tm, alive in balls:
        if not alive or not vis(y): continue
        c = TEAMS[tm][1]; hist = trail[tm]
        for k, (hx, hy) in enumerate(hist):
            rr = R*(k+1)/(len(hist)+1)*.8
            g.ellipse([hx-rr, hy-cam-rr, hx+rr, hy-cam+rr], fill=mul(c, .5))
        yy = y-cam
        g.ellipse([x-R, yy-R, x+R, yy+R], fill=mul(c, .7))
        d.ellipse([x-R, yy-R, x+R, yy+R], fill=c, outline=(255, 255, 255), width=2)
        d.ellipse([x-9, yy-10, x-2, yy-3], fill=(255, 255, 255))
        d.text((x, yy-R-13), TEAMS[tm][0], font=font(15), fill=(255, 255, 255), anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
    for ot, tm, ox, oy in out_log:
        age = t-ot
        if 0 <= age < .8 and vis(oy):
            for k in range(26):
                a = k*2.4; v = 90+(k*37 % 160)
                x, y = ox+math.cos(a)*v*age, oy-cam+math.sin(a)*v*age+200*age*age
                sz = 7*(1-age/.8)+1
                g.rectangle([x-sz, y-sz, x+sz, y+sz], fill=TEAMS[tm][1]); d.rectangle([x-sz/2, y-sz/2, x+sz/2, y+sz/2], fill=TEAMS[tm][1])
    small = glow.resize((W//4, H//4))
    a = np.asarray(img, np.float32) + np.asarray(small.filter(ImageFilter.GaussianBlur(4)).resize((W, H), Image.BILINEAR), np.float32)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(img)
    def label(xy, txt, sz, c, sw=5): d.text(xy, txt, font=font(sz), fill=c, anchor="mm", stroke_width=sw, stroke_fill=(0, 0, 0))
    out = {tm for ot, tm, *_ in out_log if ot <= t}
    d.rectangle([0, 0, W, 108], fill=(6, 5, 14))
    for n, (name, c) in enumerate(TEAMS):
        x = 45+n*90
        d.ellipse([x-18, 26, x+18, 62], fill=mul(c, .22 if n in out else 1))
        d.text((x, 84), "OUT" if n in out else name, font=font(14), fill=(110, 110, 120) if n in out else (255, 255, 255), anchor="mm")
        if n in out: d.line([(x-15, 29), (x+15, 59)], fill=(255, 255, 255), width=5)
    if t < 3: label((W/2, 330), hook, 46, (255, 235, 90))
    for ot, tm, *_ in out_log:
        if 0 <= t-ot < 1.6: label((W/2, 180), TEAMS[tm][0]+" IS OUT!", 42, TEAMS[tm][1])
    if winner is not None and t >= win_t:
        label((W/2, 420), TEAMS[winner][0], 120, TEAMS[winner][1], 9)
        label((W/2, 530), "WINS!", 90, (255, 255, 255), 9)
    return img

def main():
    p = argparse.ArgumentParser()
    p.add_argument("-o", "--out", default="race.mp4")
    p.add_argument("--duration", type=float, default=60)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--hook", default="PICK YOUR MARBLE!")
    p.add_argument("--stills", help="comma separated seconds: save PNGs instead of a video")
    a = p.parse_args()
    if a.duration < 20: sys.exit("duration must be at least 20 seconds")
    dur, (r, frames, events, out_log, winner, win_t) = best_run(a.seed, a.duration)
    print(f"winner: {TEAMS[winner][0]} | length: {dur:.1f}s | stages: {[k for _, k in r.kinds]}")
    stills = {int(float(x)*FPS) for x in a.stills.split(",")} if a.stills else None
    tmp = tempfile.mkdtemp(); video, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    if not stills:
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    trail = [[] for _ in TEAMS]
    for i, (cam, balls) in enumerate(frames):
        if stills is None or i in stills:
            img = render(i/FPS, i, r, frames, out_log, winner, win_t, trail, a.hook)
            if stills: img.save(f"{os.path.splitext(a.out)[0]}_{i//FPS}s.png")
            else: enc.stdin.write(img.tobytes())
        for x, y, tm, alive in balls: trail[tm] = (trail[tm]+[(x, y)])[-9:]
    if not stills:
        enc.stdin.close()
        if enc.wait(): sys.exit("ffmpeg failed")
        soundtrack(events, len(frames)/FPS, a.seed, wav)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", a.out], check=True)
    shutil.rmtree(tmp)

if __name__ == "__main__":
    main()
