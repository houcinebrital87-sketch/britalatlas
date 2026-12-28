---
name: core-clash-video
description: Make original "auto-battle simulation" videos (two teams, shields that break tile by tile, pegboard that picks weapons, drones, finale and winner) as MP4 with synth music and sound effects. Use for battle simulation / satisfying game videos / "who will win" shorts. Arabic triggers - فيديو معركة، محاكاة، من سيفوز، معركة الأنوية.
---

# Core Clash video

`scripts/make.py` simulates a match and renders picture and sound. Needs Python 3, `numpy`, `pillow`, `ffmpeg`. Ask before installing anything.

## Format learned from the genre
- Mirrored arena: two teams, strong contrasting colours, dark background, bloom.
- Each core sits inside a shield that is destroyed tile by tile, so progress is visible.
- A random device in the middle (balls on pegs) chooses each attack, so the viewer guesses.
- Something always moves: balls, drones, shots, particles.
- Pressure rises over time, close until late, then a big finale, winner card, fade.
- Hook in the first 3 seconds asking the viewer to pick a side. No voice.

## Steps
1. Ask only for what is missing: team names, colours, length (default 60 s), `wide` (YouTube) or `reel` (TikTok/Reels), hook text.
2. Preview: `python3 scripts/make.py --seed 3 --stills 1,20,40,55,58 -o preview.png` and look at every PNG.
3. Render: `python3 scripts/make.py -o match.mp4 --duration 60 --format reel --left "TEAM A" --right "TEAM B" --left-color "#ff7a1a" --right-color "#9b5cff" --hook "PICK YOUR SIDE!" --seed 3`
4. The script prints the winner. Another `--seed` gives another match; never edit the result by hand to fake one.
5. Check the file (duration, frames), deliver it, and ask the user to listen once.

Rendering takes about 1.5 minutes per minute of video (4 cores, 720p). Run long videos in the background.

## Rules
- Style and genre only. Do not copy another creator's arena, characters, logo, names or music.
- On-screen text is drawn without Arabic shaping: keep names and hook in Latin letters, or first add shaping with `arabic_reshaper` + `python-bidi`.
- Country, religion or real-person teams can start fights in comments; mention it once if asked for them.

## Extending
New weapon: add its name and colour to `WEAPONS`/`WCOL`, its action in `fire()`, its sound in `soundtrack()`, and change the four-way slot maths in `step()` and `draw()`.
