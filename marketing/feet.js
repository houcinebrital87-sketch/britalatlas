// Renders the "Use your feet!" driving reel with a shop book advertised on top (original art and sound).
// Usage: DEPS=<dir with node_modules> node feet.js <out dir> [shop product id]
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { fontCss } = require('./flags');
const out = process.argv[2] || 'out', id = process.argv[3] || 'screen-break';

function wav(file, { events, rpm, len }) {
  const R = 44100, a = new Float32Array(len * R);
  let seed = 1; const noise = () => ((seed = (seed * 16807) % 2147483647) / 1073741823.5) - 1;
  let ph = 0, low = 0;
  for (let i = 0; i < a.length; i++) {
    const p = i / R * 30, k = Math.min(rpm.length - 1, p | 0), r = rpm[k] + ((rpm[k + 1] ?? rpm[k]) - rpm[k]) * (p - k);
    ph += r / 30 / R; // engine: firing frequency follows the rev counter
    const s = Math.sin(2 * Math.PI * ph) + .55 * Math.sin(4 * Math.PI * ph + 1) + .35 * Math.sin(6 * Math.PI * ph) + .6 * Math.sin(Math.PI * ph);
    low += .18 * (Math.tanh(s * 1.6) + noise() * .25 - low);
    a[i] = low * (.16 + .1 * r / 8000);
  }
  const add = (t, dur, vol, fn) => { for (let i = 0; i < dur * R; i++) { const j = (t * R | 0) + i; if (j >= a.length) break; a[j] += vol * fn(i / R) * Math.min(1, i / 150) * Math.exp(-4 * i / (dur * R)); } };
  const sin = f => t => Math.sin(2 * Math.PI * f * t);
  for (const [t, kind] of events) {
    if (kind === 'beep') add(t, .25, .35, sin(660));
    if (kind === 'go') add(t + .6, .6, .4, sin(1320));
    if (kind === 'shift') { add(t, .09, .5, noise); add(t, .18, .4, sin(140)); }
    if (kind === 'brake') add(t, .7, .12, x => noise() * .6 + Math.sin(2 * Math.PI * 1900 * x));
  }
  for (let t = 1.8; t < len - .3; t += .5) add(t, .18, .3, x => Math.sin(2 * Math.PI * (90 * x - 120 * x * x)));
  const peak = a.reduce((m, v) => Math.max(m, Math.abs(v)), 0), b = Buffer.alloc(44 + a.length * 2);
  b.write('RIFF'); b.writeUInt32LE(36 + a.length * 2, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(R, 24); b.writeUInt32LE(R * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(a.length * 2, 40);
  a.forEach((v, i) => b.writeInt16LE(v / peak * 29000 | 0, 44 + i * 2));
  fs.writeFileSync(file, b);
}

(async () => {
  const shop = fs.readFileSync(path.join(__dirname, '../brital.html'), 'utf8');
  const p = JSON.parse(shop.match(/<script id="data" type="application\/json">(.*?)<\/script>/s)[1]).p.find(x => x.id === id);
  if (!p) throw new Error('no product ' + id);
  const [title, sub] = p.n.split(': ');
  const book = { title, sub: sub ? sub + ' to print and solve' : 'Printable PDF book', price: p.p ? '$' + p.p : 'FREE' };
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.join(__dirname, 'feet.html'));
  await page.evaluate(([b, c, f]) => window.setup(b, c, f), [book, 'data:image/jpeg;base64,' + p.i.split(',')[1], fontCss]);
  fs.writeFileSync(`${out}/use-your-feet-${id}-thumb.jpg`, Buffer.from(await page.evaluate(() => window.thumb()), 'base64'));
  const silent = `${out}/feet.silent.mp4`, audio = `${out}/feet.wav`, final = `${out}/use-your-feet-${id}.mp4`;
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', '30', '-i', '-', '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', silent], { stdio: ['pipe', 'inherit', 'inherit'] });
  for (let i = 0; ; i += 30) {
    const frames = await page.evaluate(i => window.render(i, 30), i);
    if (!frames.length) break;
    for (const f of frames) if (!ff.stdin.write(Buffer.from(f, 'base64'))) await new Promise(ok => ff.stdin.once('drain', ok));
  }
  ff.stdin.end(); await new Promise(ok => ff.on('close', ok));
  wav(audio, await page.evaluate(() => window.sound()));
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', silent, '-i', audio, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', final]);
  fs.unlinkSync(silent); fs.unlinkSync(audio);
  await browser.close();
  console.log(final);
})();
