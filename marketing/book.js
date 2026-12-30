// Builds the free sample and the full 195-flag coloring book.
// Usage: DEPS=<dir with node_modules> node book.js <out dir>
const { chromium } = require('playwright');
const { list, fontCss, buildArt } = require('./flags');
const out = process.argv[2] || 'out';

const css = `${fontCss}
@page{size:A4;margin:0}*{box-sizing:border-box;margin:0;padding:0}body{font-family:A,sans-serif;color:#11124a}
.page{width:210mm;height:296.8mm;padding:12mm 14mm;page-break-after:always;position:relative;overflow:hidden;display:flex;flex-direction:column}
.flag{flex:1;display:flex;flex-direction:column;justify-content:center}
.head{display:flex;align-items:flex-end;justify-content:space-between;gap:6mm;margin-bottom:3mm}
h2{font-size:19pt;font-weight:800;line-height:1.2}.r{font-size:10pt;color:#55577f}
.ref{width:30mm;height:22.5mm;border:.3mm solid #999}
.art{width:148mm;height:111mm;border:.6mm solid #222;align-self:center}
.cover{background:#2f33d6;color:#fff;justify-content:space-between;text-align:center;padding:22mm 16mm}
.cover h1{font-size:48pt;font-weight:800;line-height:1.15}.cover p{font-size:15pt;margin-top:4mm}
.wall{display:grid;grid-template-columns:repeat(5,1fr);gap:4mm}.wall img{width:100%;border-radius:2mm;display:block}
.brand{font-weight:800;font-size:22pt;color:#ffdf3a;letter-spacing:3px}
.center{justify-content:center;text-align:center;gap:8mm}.center h1{font-size:34pt;line-height:1.2}.center p{font-size:14pt}
.idx{columns:4;font-size:8pt;line-height:1.75;margin-top:6mm}
.num{position:absolute;bottom:6mm;right:14mm;font-size:8pt;color:#777}`;

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const art = await buildArt(page, list);
  const entry = c => `<div class="flag"><div class="head"><div><h2>${c.name}</h2><div class="r">${c.region} · ☐ colored</div></div><img class="ref" src="${art[c.code].color}"></div><img class="art" src="${art[c.code].line}"></div>`;
  const wall = codes => `<div class="wall">${codes.map(k => `<img src="${art[k].color}">`).join('')}</div>`;
  const cover = (title, sub, codes) => `<div class="page cover"><div><h1>${title}</h1><p>${sub}</p></div>${wall(codes)}<div class="brand">BRITAL</div></div>`;
  const how = `<div class="page center"><h1>How to color</h1><p>Look at the small flag, then color the big one.</p><p>Print on A4. For US Letter, choose “Fit to page”.</p><p>Print any page as often as you like, for your own home or class.</p></div>`;
  const save = async (name, body) => {
    await page.setContent(`<style>${css}</style>${body}`, { waitUntil: 'load' });
    await page.evaluate(() => document.fonts.ready);
    await page.pdf({ path: `${out}/${name}`, preferCSSPageSize: true, printBackground: true });
  };
  const pages = arr => { const r = []; for (let i = 0; i < arr.length; i += 2) r.push(`<div class="page">${arr.slice(i, i + 2).map(entry).join('')}<div class="num">${i / 2 + 1}</div></div>`); return r.join(''); };

  const pick = ['ma', 'br', 'in', 'us', 'tr'].map(k => list.find(c => c.code === k));
  const freePages = pick.map((c, i) => `<div class="page">${entry(c)}<div class="flag" style="flex:0 0 auto;text-align:center"><p class="r">BRITAL · free page ${i + 1} of 5</p></div></div>`).join('');
  await save('free-5-flags.pdf',
    cover('5 free flags to color', 'A free sample from BRITAL', ['ma','br','in','us','tr','jp','fr','ca','de','ng','mx','kr','za','es','it'])
    + freePages
    + `<div class="page center"><h1>Liked it?<br>Color all 195.</h1><p>Every country, one book.</p><p>Instagram: @britalplays</p></div>`);

  const order = ['Africa', 'Asia', 'Europe', 'North America', 'South America', 'Oceania'];
  const sorted = [...list].sort((a, b) => order.indexOf(a.region) - order.indexOf(b.region) || a.name.localeCompare(b.name, 'en'));
  const index = `<div class="page"><h2>All 195 countries: tick each one you finish</h2><div class="idx">${sorted.map(c => `<div>☐ ${c.name}</div>`).join('')}</div></div>`;
  await save('color-all-195-flags.pdf',
    cover('Color all 195 flags', 'Every country in the world · printable coloring book', sorted.filter((_, i) => i % 7 === 0).slice(0, 25).map(c => c.code))
    + how + index + pages(sorted));

  // Contact sheet for checking the artwork by eye.
  await page.setViewportSize({ width: 1600, height: 1000 });
  for (const [i, kind] of [[0, 'color'], [1, 'line']]) {
    await page.setContent(`<style>body{margin:0;display:grid;grid-template-columns:repeat(13,1fr);gap:4px;font:9px sans-serif;background:#ddd}img{width:100%;display:block;background:#fff}</style>` + sorted.map(c => `<div><img src="${art[c.code][kind]}">${c.name}</div>`).join(''));
    await page.screenshot({ path: `${out}/sheet-${kind}.png`, fullPage: true });
  }
  await browser.close();
})();
