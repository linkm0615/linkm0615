// node qa_captions.js <reel.html> <times.json>  -> prints JSON [{t, shown:[text...]}] of captions visible (opacity>0.9) at each old time
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const FONTDIR = process.env.FONTDIR || '/tmp/claude-0/s/857712294829/scratchpad/fonts/package/dist/public/static';
(async () => {
  const [src, tfile] = process.argv.slice(2);
  const css = fs.readFileSync(path.join(__dirname, 'base.css'), 'utf8').replaceAll('FONTDIR', 'file://' + FONTDIR);
  const js = fs.readFileSync(path.join(__dirname, 'timeline.js'), 'utf8');
  const tmp = path.resolve(src) + '.qa.html';
  fs.writeFileSync(tmp, `<!DOCTYPE html><html><head><meta charset=utf-8><style>${css}</style></head><body>${fs.readFileSync(src, 'utf8')}<script>${js}</script></body></html>`);
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  await pg.goto('file://' + tmp); await pg.evaluate(() => document.fonts.ready);
  const out = [];
  for (const t of JSON.parse(fs.readFileSync(tfile, 'utf8'))) {
    await pg.evaluate(t => render(t), t);
    out.push({ t, shown: await pg.evaluate(() => [...document.querySelectorAll('.cap')].filter(e => parseFloat(getComputedStyle(e).opacity) > 0.9).map(e => e.innerText.replace(/\s+/g, ' ').trim())) });
  }
  console.log(JSON.stringify(out)); await b.close(); fs.unlinkSync(tmp);
})();
