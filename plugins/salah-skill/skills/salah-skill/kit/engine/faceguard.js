/* مهارة صلاح — ولا حرف على الوجه: node faceguard.js <work>
   Copyright (c) 2026 Salah Alshaafi. جميع الحقوق محفوظة — All rights reserved (LICENSE).
   كُتب من الصفر لمحرّك صلاح (Salah Engine).

   الفكرة: نرسم فريمات الفحص بنفس scenes.js، بس بدل فريم الفيديو نحط «خريطة إحداثيات»:
   كل بكسل لونه يقول مكانه (الأحمر = x، الأخضر = y). نرسم الفريم مرتين: مرة الأزرق 0 ومرة 255.
     · فرق الأزرق بين الرسمتين = قد ايش الفيديو باين في البكسل هذا (الرسم فوقه ما يتغيّر بين الرسمتين).
     · الأحمر والأخضر في البكسلات الباينة يعطونا الزوم والإزاحة اللي طبّقها المشهد على الفيديو.
   بعدها نحط مربع الوجه (faces.json) على الشاشة بنفس الزوم، ونحسب قد ايش منه مغطى برسم أو كابشن.
   الشخص المقصوص (لحظات العمق) ياخذ نفس الخريطة، فالكلام اللي ورا الراس ما ينحسبش — هو مش على الوجه.
   يكتب faceguard.json — check.py يقراه. */
const fs = require('fs'), path = require('path');
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const WORK = path.resolve(process.argv[2] || '.');
const FPS = 30;
const readJSON = (f, d) => { try { return JSON.parse(fs.readFileSync(path.join(WORK, f), 'utf8')); } catch (e) { return d; } };
const caps = readJSON('caps.json', null);
const theme = readJSON('theme.json', {});
const voice = readJSON('voice.json', null);
const total = (caps && caps.total) || readJSON('cut.json', {}).total || 0;
const faces = (readJSON('faces.json', {}) || {}).faces || {};
const pad = n => String(n).padStart(5, '0');
let behind = readJSON('behind.json', null);
if (behind && !Array.isArray(behind)) behind = behind.ranges || behind.frames || null;
const inBehind = n => !behind || behind.some(r => Array.isArray(r) ? n >= r[0] && n <= r[1] : n === r);

(async () => {
  const keys = Object.keys(faces).map(Number).sort((a, b) => a - b);
  if (!caps || !keys.length) {
    fs.writeFileSync(path.join(WORK, 'faceguard.json'), JSON.stringify({ checked: 0, note: !caps ? 'no caps' : 'no face' }));
    console.log('🙂 ما فيش وجه نفحصه'); return;
  }
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_PATH, headless: 'new',
    args: ['--no-sandbox', '--allow-file-access-from-files', '--disable-web-security', '--force-device-scale-factor=1']
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  page.on('pageerror', e => console.log('[faceguard] ' + e.message));
  await page.goto('file://' + WORK + '/engine.html', { waitUntil: 'load' });
  await page.evaluate(d => window.init(d), { caps, theme, total, fps: FPS, voice });

  /* خريطتين الإحداثيات (الأزرق 0 و 255) — مرة وحدة */
  await page.evaluate(async () => {
    const W = 1080, H = 1920, c = document.createElement('canvas'); c.width = W; c.height = H;
    const g = c.getContext('2d'), im = g.createImageData(W, H), d = im.data;
    const blob = () => new Promise(r => c.toBlob(b => r(URL.createObjectURL(b)), 'image/png'));
    window.__FG = { maps: [], W, H };
    for (const blue of [0, 255]) {
      for (let y = 0, i = 0; y < H; y++) { const gy = Math.round(y * 255 / (H - 1));
        for (let x = 0; x < W; x++, i += 4) { d[i] = Math.round(x * 255 / (W - 1)); d[i + 1] = gy; d[i + 2] = blue; d[i + 3] = 255; } }
      g.putImageData(im, 0, 0); __FG.maps.push({ url: await blob(), canvas: (() => { const k = document.createElement('canvas'); k.width = W; k.height = H; k.getContext('2d').drawImage(c, 0, 0); return k; })() });
    }
    /* الشخص المقصوص بنفس الخريطة: شكله من القصّ، ولونه من الخريطة */
    __FG.person = async (src, which) => {
      if (!src) return null;
      const im = await new Promise(r => { const m = new Image(); m.onload = () => r(m); m.onerror = () => r(null); m.src = src; });
      if (!im) return null;
      const k = document.createElement('canvas'); k.width = W; k.height = H; const q = k.getContext('2d');
      q.drawImage(im, 0, 0, W, H); q.globalCompositeOperation = 'source-in'; q.drawImage(__FG.maps[which].canvas, 0, 0);
      return await new Promise(r => k.toBlob(b => r(URL.createObjectURL(b)), 'image/png'));
    };
    /* فريم واحد: كم من الوجه مغطى (0..1)، أو null لو الفيديو مش باين أصلًا */
    __FG.check = async (t, prs, box) => {
      const cv = document.getElementById('cv'), X = cv.getContext('2d', { willReadFrequently: true });
      const shots = [];
      for (const which of [0, 1]) {
        const p = await __FG.person(prs, which);
        await window.drawFrame(t, __FG.maps[which].url, p);
        shots.push(X.getImageData(0, 0, W, H).data);
        if (p) URL.revokeObjectURL(p);
      }
      const [A, B] = shots, vis = i => (B[i + 2] - A[i + 2]) / 255;
      /* الزوم والإزاحة: مربعات صغرى على البكسلات الباينة كامل، مع مرور ثاني بلا الشواذ */
      let pts = [];
      for (let y = 3; y < H; y += 7) for (let x = 3; x < W; x += 7) {
        const i = (y * W + x) * 4; if (vis(i) > .97) pts.push([A[i] / 255 * (W - 1), A[i + 1] / 255 * (H - 1), x, y]);
      }
      if (pts.length < 300) return { hidden: true };
      let s = 1, tx = 0, ty = 0;
      for (let pass = 0; pass < 2; pass++) {
        const n = pts.length; let mx = 0, my = 0, mu = 0, mv = 0;
        for (const p of pts) { mx += p[0]; my += p[1]; mu += p[2]; mv += p[3]; }
        mx /= n; my /= n; mu /= n; mv /= n; let num = 0, den = 0;
        for (const p of pts) { num += (p[0] - mx) * (p[2] - mu) + (p[1] - my) * (p[3] - mv); den += (p[0] - mx) ** 2 + (p[1] - my) ** 2; }
        s = den ? num / den : 1; tx = mu - s * mx; ty = mv - s * my;
        if (pass === 0) { const keep = pts.filter(p => Math.hypot(s * p[0] + tx - p[2], s * p[1] + ty - p[3]) < 18); if (keep.length >= 300) pts = keep; }
      }
      /* وسط الوجه: من تحت الجبهة لين الذقن، بلا حواف الشعر والأذنين */
      const fx0 = (box[0] + box[2] * .15) * W, fx1 = (box[0] + box[2] * .85) * W;
      const fy0 = (box[1] + box[3] * .14) * H, fy1 = (box[1] + box[3] * 1.0) * H;
      const x0 = Math.max(0, Math.floor(s * fx0 + tx)), x1 = Math.min(W - 1, Math.ceil(s * fx1 + tx));
      const y0 = Math.max(0, Math.floor(s * fy0 + ty)), y1 = Math.min(H - 1, Math.ceil(s * fy1 + ty));
      if (x1 - x0 < 8 || y1 - y0 < 8) return { offscreen: true };
      let all = 0, hid = 0;
      for (let y = y0; y <= y1; y += 3) for (let x = x0; x <= x1; x += 3) { all++; if (vis((y * W + x) * 4) < .55) hid++; }
      return { cover: hid / all, zoom: s, box: [x0, y0, x1, y1] };
    };
  });

  const res = [];
  for (const n of keys) {
    const t = (n - 1) / FPS; if (t > total) continue;
    const p = 'bt/person/' + pad(n) + '.png';
    const prs = inBehind(n) && fs.existsSync(path.join(WORK, p)) ? p : null;
    const r = await page.evaluate((t, prs, box) => __FG.check(t, prs, box), t, prs, faces[n]);
    res.push(Object.assign({ t: +t.toFixed(2) }, r));
  }
  await browser.close();
  const seen = res.filter(r => r.cover != null);
  const worst = seen.reduce((m, r) => r.cover > (m ? m.cover : -1) ? r : m, null);
  fs.writeFileSync(path.join(WORK, 'faceguard.json'), JSON.stringify({ checked: seen.length, hidden: res.filter(r => r.hidden).length, worst, samples: res }, null, 0));
  console.log(`🙂 فحص الوجه: ${seen.length} فريم` + (worst ? ` · أكثر تغطية ${(worst.cover * 100).toFixed(1)}٪ عند ${worst.t}ث` : ''));
})().catch(e => { console.error('[faceguard] ' + e.stack); process.exit(1); });
