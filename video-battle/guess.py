#!/usr/bin/env python3
"""'Guess it before I finish drawing' short for the drawing books (1080x1920).
usage: python3 guess.py [voiceover.mp3]     (the voice is mixed over the sound effects)"""
import math, os, subprocess, sys, wave, tempfile
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
INK, PAPER, YELLOW, RED, WHITE = (32, 28, 30), (252, 247, 236), (255, 208, 60), (232, 66, 56), (255, 255, 255)

def E(cx, cy, rx, ry, rot=0, a0=0, a1=360):
    t = np.radians(np.linspace(a0, a1, max(12, int(abs(a1-a0)/6))))
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    x, y = rx*np.cos(t), ry*np.sin(t)
    return np.c_[cx + x*c - y*s, cy + x*s + y*c]
L = lambda *p: np.array(p, float)

# every shape: (points, fill colour or None); drawn in this order, painter style
PINK, CREAM, ORANGE = (250, 180, 190), (244, 234, 214), (248, 134, 48)
RABBIT = [
    (E(400, 190, 75, 210, -12), CREAM), (E(400, 200, 35, 150, -12), PINK),
    (E(600, 190, 75, 210, 12), CREAM),  (E(600, 200, 35, 150, 12), PINK),
    (E(500, 760, 190, 190), CREAM), (E(500, 480, 230, 200), CREAM),
    (E(420, 450, 24, 32), INK), (E(580, 450, 24, 32), INK),
    (E(500, 530, 34, 22), PINK), (L((500, 552), (500, 585), (465, 605)), None), (L((500, 585), (535, 605)), None),
    (E(385, 930, 90, 48), WHITE), (E(615, 930, 90, 48), WHITE),
    (L((465, 700), (500, 850), (535, 700), (465, 700)), ORANGE), (L((500, 698), (470, 645)), None), (L((500, 698), (535, 648)), None),
]
CAT = [
    (L((720, 830), (840, 800), (870, 680), (840, 600), (805, 640), (815, 730), (700, 770)), ORANGE),
    (E(500, 760, 200, 190), ORANGE), (E(500, 790, 105, 130), CREAM),
    (L((300, 330), (285, 110), (450, 240)), ORANGE), (L((550, 240), (715, 110), (700, 330)), ORANGE),
    (E(500, 420, 250, 210), ORANGE),
    (E(410, 400, 28, 38), INK), (E(590, 400, 28, 38), INK),
    (L((470, 470), (530, 470), (500, 505), (470, 470)), PINK),
    (L((500, 505), (500, 535), (455, 560)), None), (L((500, 535), (545, 560)), None),
    (L((340, 470), (180, 440)), None), (L((340, 510), (180, 530)), None),
    (L((660, 470), (820, 440)), None), (L((660, 510), (820, 530)), None),
    (E(400, 925, 80, 45), ORANGE), (E(600, 925, 80, 45), ORANGE),
]
FOX = [     # never finished on screen: the viewers answer in the comments
    (L((700, 850), (880, 830), (940, 660), (870, 520), (850, 650), (770, 740), (650, 760)), ORANGE),
    (L((880, 590), (940, 660), (915, 735), (870, 690), (862, 640)), WHITE),
    (E(500, 780, 180, 180), ORANGE),
    (L((270, 340), (240, 70), (440, 230)), ORANGE), (L((560, 230), (760, 70), (730, 340)), ORANGE),
    (L((200, 390), (330, 230), (500, 200), (670, 230), (800, 390), (620, 560), (500, 620), (380, 560), (200, 390)), ORANGE),
    (L((200, 390), (400, 430), (500, 620), (380, 560), (200, 390)), WHITE),
    (L((800, 390), (600, 430), (500, 620), (620, 560), (800, 390)), WHITE),
    (E(400, 360, 26, 34), INK), (E(600, 360, 26, 34), INK), (E(500, 600, 40, 30), INK),
    (E(410, 935, 70, 40), INK), (E(590, 935, 70, 40), INK),
]

def font(size):
    for p in [os.path.join(HERE, "font.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]:
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)

def text(d, y, s, size, fill=INK, x=W/2, stroke=0, sfill=WHITE):
    while d.textlength(s, font=font(size)) > W-90: size -= 2
    d.text((x, y), s, fill, font(size), anchor="mm", stroke_width=stroke, stroke_fill=sfill)

BOX = (90, 520, 900)                                      # drawing area: left, top, size
def animal(shapes, progress, colour):
    """paper card with the drawing at 0..1 of its strokes; colour fades the fills in"""
    S = 2; n = BOX[2]
    im = Image.new("RGB", (n*S, n*S), WHITE); d = ImageDraw.Draw(im)
    pts = [p*(n*S/1050) + (25*S, 15*S) for p, _ in shapes]
    lens = [np.linalg.norm(np.diff(p, axis=0), axis=1) for p in pts]
    left = sum(l.sum() for l in lens)*progress; tip = None
    for p, l, (_, fill) in zip(pts, lens, shapes):
        if colour > 0 and fill:
            f = tuple(int(255 + (c-255)*colour) for c in fill)
            d.polygon([tuple(q) for q in p], fill=f)
        if left <= 0: continue
        if l.sum() <= left: seg = p
        else:
            c = np.concatenate([[0], np.cumsum(l)]); k = int(np.searchsorted(c, left))
            end = p[k-1] + (p[k]-p[k-1])*((left-c[k-1])/max(l[k-1], 1e-6))
            seg = np.vstack([p[:k], end])
        left -= l.sum(); tip = seg[-1]
        d.line([tuple(q) for q in seg], fill=INK, width=11*S, joint="curve")
        for q in (seg[0], seg[-1]): d.ellipse((q[0]-5*S, q[1]-5*S, q[0]+5*S, q[1]+5*S), fill=INK)
    if tip is not None and progress < 1:                   # pencil at the tip
        x, y = tip
        def P(a, b): return (x + (a*.707 + b*.707)*S, y + (-a*.707 + b*.707)*S)
        d.polygon([P(0, 0), P(45, -22), P(45, 22)], fill=(235, 200, 150))
        d.polygon([P(0, 0), P(16, -8), P(16, 8)], fill=INK)
        d.polygon([P(45, -22), P(190, -22), P(190, 22), P(45, 22)], fill=YELLOW, outline=INK)
        d.polygon([P(190, -22), P(230, -22), P(230, 22), P(190, 22)], fill=PINK, outline=INK)
    return im.resize((n, n), Image.LANCZOS)

def cover():
    return Image.open(os.path.join(HERE, "book-cover.jpg")).convert("RGB").crop((0, 150, 900, 870))

# ---------- timeline (seconds): must match the voice-over script ----------
HOOK = 2.5
ROUNDS = [  # shapes, start, draw seconds, stop at, answer (None = comments)
    (RABBIT, 2.5, 4.5, 1.00, "RABBIT!"),
    (CAT,    10.0, 3.8, 1.00, "CAT!"),
    (FOX,    16.3, 3.7, 0.56, None),
]
AD, END = 23.0, 31.0
ease = lambda x: max(0.0, min(1.0, x))

def scene(t):
    if t >= AD:
        im = Image.new("RGB", (W, H), (24, 20, 44)); d = ImageDraw.Draw(im); u = t-AD
        text(d, 250, "DRAW 24 ANIMALS", 86, WHITE); text(d, 360, "STEP BY STEP", 86, YELLOW)
        k = .9 + .1*ease(u*3)
        c = cover().resize((int(980*k), int(784*k)), Image.LANCZOS); im.paste(c, ((W-c.width)//2, 860-c.height//2))
        if u > 1.2: text(d, 1310, "+ Color 60 Flags + Moroccan Zellige", 48, WHITE); text(d, 1385, "129 printable pages (PDF)", 48, WHITE)
        if u > 2.8:
            d.rounded_rectangle((250, 1455, 830, 1605), 75, fill=YELLOW); text(d, 1530, "ALL 3 FOR $9", 74)
        if u > 4.3: text(d, 1690 + 10*math.sin(t*7), "LINK IN BIO", 80, WHITE)
        return im
    im = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 440), fill=(24, 20, 44))
    text(d, 215, "GUESS IT BEFORE", 82, WHITE); text(d, 325, "I FINISH DRAWING!", 82, YELLOW)
    cur = 0
    for i, r in enumerate(ROUNDS):
        if t >= r[1]: cur = i
    shapes, start, dur, stop, answer = ROUNDS[cur]
    if t < HOOK:                                           # teaser: three question marks
        for k, x in enumerate((230, 540, 850)):
            if t > k*.5: text(d, 960, "?", 330, (RED, ORANGE, (40, 110, 220))[k], x=x)
        text(d, 1300, "3 drawings. Can you get all 3?", 56)
        return im
    u = t-start
    p = ease(u/dur)*stop
    revealed = answer and u > dur+1.5
    art = animal(shapes, 1.0 if revealed else p, ease((u-dur-1.5)*3) if revealed else 0)
    d.rounded_rectangle((BOX[0]-10, BOX[1]-10, BOX[0]+BOX[2]+10, BOX[1]+BOX[2]+10), 40, fill=WHITE, outline=INK, width=8)
    im.paste(art, (BOX[0], BOX[1]))
    d.rounded_rectangle((390, 448, 690, 508), 30, fill=RED); text(d, 478, f"ROUND {cur+1}/3", 38, WHITE)
    if u > dur:
        if answer and not revealed:                        # 3 2 1
            k = 3 - int((u-dur)/.5); frac = ((u-dur) % .5)/.5
            text(d, 1560, str(max(k, 1)), int(230 - 70*frac), RED)
        elif answer:
            text(d, 1560, answer, int(130 + 40*max(0, 1-(u-dur-1.5)*5)), RED, stroke=6, sfill=INK)
        else:
            text(d, 1525, "WHAT IS IT?", 120, RED)
            text(d, 1650 + 8*math.sin(t*8), "COMMENT YOUR GUESS", 66)
    else:
        text(d, 1560, "What is it?", 72)
        d.rounded_rectangle((190, 1650, 890, 1678), 14, fill=(225, 216, 200))
        d.rounded_rectangle((190, 1650, 190 + max(28, 700*u/dur), 1678), 14, fill=RED)
    return im

def sound(path):
    sr = 44100; out = np.zeros(int(END*sr)); rng = np.random.default_rng(1)
    def put(t, s, g):
        i = int(t*sr); n = min(len(s), len(out)-i)
        if n > 0: out[i:i+n] += s[:n]*g
    def note(f, dur=.4, dec=9):
        x = np.arange(int(dur*sr))/sr
        return np.sin(2*np.pi*f*x)*np.exp(-x*dec)*np.minimum(x*300, 1)
    for k in range(int(END/.25)):                          # light music bed
        put(k*.25, note([523, 659, 784, 659, 587, 740, 880, 740][(k//1) % 8], .22, 14), .045)
        if k % 4 == 0: put(k*.25, note([131, 147][(k//16) % 2], .6, 6), .12)
    for k in range(3): put(k*.5, note(600+150*k, .3), .3)
    for shapes, start, dur, stop, answer in ROUNDS:
        for t in np.arange(start, start+dur, .16):         # pencil scratching
            n = np.convolve(rng.standard_normal(int(.11*sr)), [1, -1], "same")
            put(t, n*np.hanning(len(n)), .045)
        if answer:
            for k in range(3): put(start+dur+k*.5, note(880, .12, 30), .3)
            for i, f in enumerate((784, 988, 1175)): put(start+dur+1.5+i*.08, note(f, .7, 6), .25)
        else:
            for k in range(4): put(start+dur+k*.5, note(300-20*k, .25, 14), .35)
    for i, f in enumerate((523, 659, 784, 1047)): put(AD+i*.09, note(f, 1.2, 4), .2)
    put(AD+2.8, note(1319, .6, 6), .25)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.tanh(out)*30000).astype(np.int16).tobytes())

def main():
    voice = sys.argv[1] if len(sys.argv) > 1 else None
    out = "guess-voice.mp4" if voice else "guess.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        sfx = os.path.join(tmp, "s.wav"); sound(sfx)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", sfx]
        if voice: cmd += ["-i", voice, "-filter_complex", "[1]volume=0.45[a];[2]volume=1.3[b];[a][b]amix=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5[m]", "-map", "0:v", "-map", "[m]"]
        else: cmd += ["-af", "loudnorm=I=-18:TP=-1.5"]
        cmd += ["-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-t", str(END), "-movflags", "+faststart", out]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(int(END*FPS)): ff.stdin.write(scene(f/FPS).tobytes())
        ff.stdin.close(); assert ff.wait() == 0
    print("done:", out)

if __name__ == "__main__": main()
