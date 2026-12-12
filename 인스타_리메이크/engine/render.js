// node render.js reel <html> <out.mp4> <secs>
// node render.js cards <html> <outdir> <prefix>
// node render.js preview <html> <out.jpg> <height> t1 t2 ...
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path'), { spawn, execFileSync } = require('child_process');
const FONTDIR = process.env.FONTDIR || '/tmp/claude-0/s/857712294829/scratchpad/fonts/package/dist/public/static';
const E = __dirname;
function build(src, tmp) {
  const css = fs.readFileSync(path.join(E, 'base.css'), 'utf8').replaceAll('FONTDIR', 'file://' + FONTDIR);
  const js = fs.readFileSync(path.join(E, 'timeline.js'), 'utf8');
  fs.writeFileSync(tmp, `<!DOCTYPE html><html><head><meta charset=utf-8><style>${css}</style></head><body>${fs.readFileSync(src, 'utf8')}<script>${js}</script></body></html>`);
}
async function open(src, w, h) {
  const tmp = path.resolve(src) + '.build.html'; build(src, tmp);
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: w, height: h } });
  await pg.goto('file://' + tmp); await pg.evaluate(() => document.fonts.ready); await pg.waitForTimeout(300);
  return { b, pg, tmp };
}
(async () => {
  const [mode, src, out, a4, ...rest] = process.argv.slice(2);
  if (mode === 'reel') {
    // optional: AUDIO=<wav> plays under the video; TIMEMAP=<json {old,new}> stretches scene times to fit it
    const map = process.env.TIMEMAP ? JSON.parse(fs.readFileSync(process.env.TIMEMAP, 'utf8')) : null;
    const secs = map ? map.new[map.new.length - 1] : parseFloat(a4);
    const warp = T => { if (!map) return T; const { old: o, new: w } = map;
      for (let k = 1; k < w.length; k++) if (T <= w[k] || k === w.length - 1) return o[k - 1] + (T - w[k - 1]) * (o[k] - o[k - 1]) / (w[k] - w[k - 1]); };
    const fps = 30, n = Math.round(secs * fps);
    const { b, pg, tmp } = await open(src, 1080, 1920);
    const audio = process.env.AUDIO ? ['-i', process.env.AUDIO, '-af', 'apad', '-ar', '48000', '-ac', '2'] : ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo'];
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', '' + fps, '-c:v', 'mjpeg', '-i', '-',
      ...audio, '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '19',
      '-preset', 'medium', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
    for (let i = 0; i < n; i++) {
      await pg.evaluate(t => render(t), warp(i / fps));
      const buf = await pg.screenshot({ type: 'jpeg', quality: 93 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    }
    ff.stdin.end(); await new Promise(r => ff.on('close', r)); await b.close(); fs.unlinkSync(tmp);
  } else if (mode === 'cards') {
    fs.mkdirSync(out, { recursive: true });
    const { b, pg, tmp } = await open(src, 1080, 1350);
    await pg.evaluate(() => render(999));
    const pages = await pg.$$('.page');
    for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: path.join(out, `${a4}_${String(i + 1).padStart(2, '0')}.jpg`), type: 'jpeg', quality: 95 });
    await b.close(); fs.unlinkSync(tmp);
  } else if (mode === 'preview') {
    const h = parseInt(a4); const { b, pg, tmp } = await open(src, 1080, h);
    const files = [];
    for (const [i, t] of rest.entries()) { await pg.evaluate(t => render(t), parseFloat(t)); const f = `${out}.${i}.png`; await pg.screenshot({ path: f }); files.push(f); }
    await b.close(); fs.unlinkSync(tmp);
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...files.flatMap(f => ['-i', f]), '-filter_complex',
      files.map((_, i) => `[${i}]scale=360:-1[v${i}]`).join(';') + ';' + files.map((_, i) => `[v${i}]`).join('') + `hstack=inputs=${files.length}`, out]);
    files.forEach(f => fs.unlinkSync(f));
  }
})();
