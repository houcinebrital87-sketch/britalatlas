// 195 countries: 193 UN members + Vatican City + Palestine. Art: flag-icons (MIT). Names: world-countries.
const fs = require('fs');
const path = require('path');
const dep = n => path.dirname(require.resolve(n + '/package.json', { paths: [process.env.DEPS || process.cwd()] }));
const NAMES = { CD: 'DR Congo', CG: 'Republic of the Congo', CI: "Côte d'Ivoire", TR: 'Türkiye', VA: 'Vatican City', PS: 'Palestine' };
const all = require(dep('world-countries') + '/countries.json');
const list = all.filter(c => c.unMember || c.cca2 === 'VA' || c.cca2 === 'PS').map(c => ({
  code: c.cca2.toLowerCase(),
  name: NAMES[c.cca2] || c.name.common,
  region: c.region === 'Americas' ? (c.subregion === 'South America' ? 'South America' : 'North America') : c.region,
}));
if (list.length !== 195) throw new Error('expected 195 countries, got ' + list.length);
const svg = code => fs.readFileSync(`${dep('flag-icons')}/flags/4x3/${code}.svg`, 'utf8');
const font = w => 'data:font/woff2;base64,' + fs.readFileSync(`${dep('@fontsource/alexandria')}/files/alexandria-latin-${w}-normal.woff2`).toString('base64');
const fontCss = [400, 600, 800].map(w => `@font-face{font-family:A;font-weight:${w};src:url(${font(w)})}`).join('')
  + `@font-face{font-family:A;font-weight:400;unicode-range:U+0100-024F;src:url(data:font/woff2;base64,${fs.readFileSync(dep('@fontsource/alexandria') + '/files/alexandria-latin-ext-400-normal.woff2').toString('base64')})}`;
// Turns a colored flag into line art. Runs in the browser.
function outline([src, width]) {
  const doc = new DOMParser().parseFromString(src, 'image/svg+xml');
  const root = doc.documentElement;
  for (const el of root.querySelectorAll('path,rect,circle,ellipse,polygon,polyline,line,use,g,text')) {
    if (el.closest('clipPath,mask')) continue;
    el.removeAttribute('style');
    if (el.tagName === 'g' || el.tagName === 'use') {
      el.removeAttribute('fill'); el.removeAttribute('stroke'); el.removeAttribute('stroke-width');
      continue;
    }
    el.setAttribute('fill', '#fff');
    el.setAttribute('stroke', '#222');
    el.setAttribute('stroke-width', String(width));
    el.setAttribute('vector-effect', 'non-scaling-stroke');
    el.removeAttribute('opacity'); el.removeAttribute('fill-opacity'); el.removeAttribute('stroke-opacity');
  }
  root.setAttribute('width', '640'); root.setAttribute('height', '480');
  return new XMLSerializer().serializeToString(root);
}
// The US source file does not convert to clean line art, so it is drawn here.
function usLine(width) {
  const star = (x, y) => '<polygon points="' + [...Array(10)].map((_, i) => {
    const a = -Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 5 : 12.5;
    return `${(x + r * Math.cos(a)).toFixed(1)},${(y + r * Math.sin(a)).toFixed(1)}`;
  }).join(' ') + '"/>';
  let b = '';
  for (let i = 0; i < 13; i++) b += `<rect x="0" y="${(i * 480 / 13).toFixed(2)}" width="640" height="${(480 / 13).toFixed(2)}"/>`;
  const w = 364.8, h = 7 * 480 / 13;
  b += `<rect x="0" y="0" width="${w}" height="${h.toFixed(2)}"/>`;
  for (let r = 0; r < 9; r++) for (let c = r % 2; c < 11; c += 2) b += star((c + 1) * w / 12, (r + 1) * h / 10);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480" width="640" height="480" fill="#fff" stroke="#222" stroke-width="${width + .5}">${b}</svg>`;
}
const uri = s => 'data:image/svg+xml;base64,' + Buffer.from(s).toString('base64');

// Color and line-art data URLs for each country, keyed by code. Needs a browser page.
async function buildArt(page, countries, width = 0.7) {
  const art = {};
  for (const c of countries) art[c.code] = { color: uri(svg(c.code)), line: uri(c.code === 'us' ? usLine(width) : await page.evaluate(outline, [svg(c.code), width])) };
  return art;
}
module.exports = { list, svg, fontCss, buildArt };
