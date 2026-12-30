// Renders the marketing videos (1080x1920 MP4 with original sound).
// Usage: DEPS=<dir with node_modules> node render.js <out dir> [id ...]
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { list, fontCss, buildArt } = require('./flags');
const out = process.argv[2] || 'out';
const all = list.map(c => c.code), region = r => list.filter(c => c.region === r).map(c => c.code);
const VIDEOS = [
  { id: '01-race-color-winner', type: 'race', ending: 'color', seed: 7, len: 26, codes: all, title: '195 COUNTRIES', sub: 'Only one survives', hook: 'Pick your country now!' },
  { id: '02-calendar-2027', type: 'calendar' },
  { id: '03-race-africa', type: 'race', ending: 'comment', seed: 11, len: 22, codes: region('Africa'), title: 'AFRICA ARENA', sub: '54 enter, 1 survives', hook: 'Who wins? Guess now!' },
  { id: '04-quiz-memory', type: 'quiz', codes: ['br', 'jp', 'ca'] },
  { id: '05-race-europe-color', type: 'race', ending: 'color', seed: 23, len: 22, codes: region('Europe'), title: 'EUROPE ARENA', sub: 'The winner gets colored', hook: 'Pick your champion!' },
  { id: '06-free-5-pages', type: 'free', codes: ['ma', 'br', 'in', 'us', 'tr'] },
  { id: '07-race-asia', type: 'race', ending: 'comment', seed: 41, len: 22, codes: region('Asia'), title: 'ASIA ARENA', sub: 'Last flag standing', hook: 'Is yours in here?' },
  { id: '08-parents', type: 'promo', codes: ['ma', 'br', 'in'], hook: ['Kids glued', 'to a screen?', 'Print this tonight.'], steps: ['1. Print a flag', '2. Color it together', '3. Find it on a map'], who: 'For parents' },
  { id: '09-teachers', type: 'promo', codes: ['br', 'tr', 'us'], hook: ['Teachers:', 'need a quiet', 'geography activity?'], steps: ['Hand out a flag', 'Students color it', 'Then find the country'], who: 'For your classroom' },
  { id: '10-whats-inside', type: 'promo', codes: ['in', 'ma', 'br'], hook: ['A flag coloring', 'page, free.', 'See what you get.'], steps: ['The country name', 'A small color guide', 'A big flag to color'], who: 'Try it before you buy' },
  // Needs VOICE=<voice-over file>; cuts match the pauses in that recording.
  { id: '11-voice-bundle', type: 'voice', codes: ['br'], cuts: [0, 1.7, 3.23, 5.6, 8.75, 11.29, 13.33, 17.87, 19.99], end: 23 },
];

// Original synthesized audio: a light loop, a pop per elimination, a chime on the win.
function wav(file, seconds, events) {
  const R = 44100, a = new Float32Array(Math.ceil(seconds * R));
  const tone = (t, f, dur, vol, drop = 0) => {
    let ph = 0;
    for (let i = 0; i < dur * R; i++) {
      const j = Math.floor(t * R) + i; if (j >= a.length) break;
      ph += 2 * Math.PI * (f - drop * i / R) / R;
      a[j] += vol * Math.sin(ph) * Math.min(1, i / 200) * Math.exp(-4 * i / (dur * R));
    }
  };
  const notes = [262, 330, 392, 330, 294, 349, 440, 349];
  for (let i = 0; i * .25 < seconds; i++) { tone(i * .25, notes[(i >> 1) % 8] * (i % 2 ? 2 : 1), .24, .07); if (i % 4 === 0) tone(i * .25, 110, .18, .25, 300); }
  let last = -1;
  for (const [t, kind] of events) {
    if (kind === 'out') { if (t - last < .05) continue; last = t; tone(t, 620 + 300 * ((t * 7) % 1), .09, .18, 2500); }
    if (kind === 'tick') tone(t, 880, .12, .3);
    if (kind === 'paint') [523, 659, 784].forEach((f, i) => tone(t + i * .09, f, .4, .16));
    if (kind === 'win') [523, 659, 784, 1047].forEach((f, i) => tone(t + i * .13, f, .6, .25));
  }
  const b = Buffer.alloc(44 + a.length * 2);
  b.write('RIFF'); b.writeUInt32LE(36 + a.length * 2, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(R, 24); b.writeUInt32LE(R * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(a.length * 2, 40);
  a.forEach((v, i) => b.writeInt16LE(Math.max(-1, Math.min(1, v)) * 32000, 44 + i * 2));
  fs.writeFileSync(file, b);
}

(async () => {
  const shop = fs.readFileSync(path.join(__dirname, '../brital.html'), 'utf8');
  const products = JSON.parse(shop.match(/<script id="data" type="application\/json">(.*?)<\/script>/s)[1]).p;
  const image = id => products.find(p => p.id === id).i;
  const cover = image('color-2027');
  const browser = await chromium.launch();
  const helper = await browser.newPage();
  const art = await buildArt(helper, list, 2.6);
  const names = Object.fromEntries(list.map(c => [c.code, c.name]));
  const only = process.argv.slice(3);
  for (const v of VIDEOS.filter(v => (!only.length || only.includes(v.id)) && (v.type !== 'voice' || process.env.VOICE))) {
    const page = await browser.newPage();
    await page.goto('file://' + path.join(__dirname, 'video.html'));
    const need = v.type === 'calendar' ? { cover } : Object.fromEntries(v.codes.map(c => [c, art[c]]));
    if (v.type === 'voice') need.bundle = image('draw-bundle');
    await page.evaluate(([v, a, f]) => window.setup(v, a, f), [{ ...v, names }, need, fontCss]);
    const silent = `${out}/${v.id}.silent.mp4`;
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', '30', '-i', '-', '-c:v', 'libx264', '-crf', '21', '-pix_fmt', 'yuv420p', silent], { stdio: ['pipe', 'inherit', 'inherit'] });
    let frames = 0;
    for (;;) {
      const r = await page.evaluate(() => window.render(30));
      for (const f of r.out) { if (!ff.stdin.write(Buffer.from(f, 'base64'))) await new Promise(ok => ff.stdin.once('drain', ok)); frames++; }
      if (r.done) break;
    }
    ff.stdin.end(); await new Promise(ok => ff.on('close', ok));
    wav(`${out}/${v.id}.wav`, frames / 30, await page.evaluate(() => window.events()));
    const audio = v.type === 'voice'
      ? ['-i', process.env.VOICE, '-filter_complex', '[1:a]volume=-7dB[m];[2:a]aresample=44100[s];[m][s]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]', '-map', '0:v', '-map', '[a]']
      : ['-af', 'volume=6dB'];
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', silent, '-i', `${out}/${v.id}.wav`, ...audio, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', `${out}/${v.id}.mp4`]);
    fs.unlinkSync(silent); fs.unlinkSync(`${out}/${v.id}.wav`);
    console.log(v.id, (frames / 30).toFixed(1) + 's');
    await page.close();
  }
  await browser.close();
})();
