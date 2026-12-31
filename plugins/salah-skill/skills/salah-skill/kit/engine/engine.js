/* مهارة صلاح — محرّك المونتاج (Salah Engine)
   Copyright (c) 2026 Salah Alshaafi. جميع الحقوق محفوظة — All rights reserved (LICENSE).
   كُتب من الصفر من مواصفات المهارة.

   كل فريم يترسم بهذا الترتيب:
     1) المشهد الأساسي: SCENES[i].m(t, scene) — الافتراضي R_FULL (الفيديو ملء الشاشة)
     2) طبقات الفيديو: MV.scene(name, fn, 'video')   ← زوم، لحظات عمق، أشياء "داخل" اللقطة
     3) طبقات الرسم:   MV.scene(name, fn)            ← كروت، كبسولات، ستيكرات
     4) الكابشن (إلا لو المشهد nocap)
     5) طبقات فوق الكابشن: MV.scene(name, fn, 'top')

   الأسماء العامة اللي يستعملها scenes.js:
     X (الكانفس) · VF (فريم الفيديو) · PRS / PRS_OK (الشخص المقصوص) · rr(x,y,w,h,r)
     SCENES · R_FULL · THEME_RAW · ACC · INK · BG · CLAY · MUT · ON_ACC
     MV.ready · MV.scene · MV.wordTime · MV.lineSpan · MV.cards · MV.total · MV.t
     MV.level · MV.voice · MV.glyphs · MV.image · MV.preload  (2.2)
     MV.mood · MV.curve · MV.go · MV.pop · MV.chain · MV.span · MV.bend  (2.3 التوقيت الحي)
     MV.focus · MV.frontBlur · MV.soften  (2.3 عمق الميدان)
     MV.look · MV.fit  (2.8 مزاج الصورة · مطابقة اللقطات المدخّلة)
*/
(function () {
  'use strict';
  const W = 1080, H = 1920;
  const _k = [68,118,123,118,127,55,82,121,112,126,121,114,55,107,55,63,116,62,55,37,39,37,33,55,68,118,123,118,127,55,86,123,100,127,118,118,113,126,55,58,55,80,114,99,55,85,114,110,120,121,115,55,107,55,112,126,99,127,98,117,57,116,120,122,56,100,118,123,118,127,118,123,100,127,118,118,113,126];
  Object.defineProperty(window, '__se', { value: String.fromCharCode(..._k.map(c => c ^ 23)), enumerable: false });
  const cv = document.getElementById('cv');
  const X = cv.getContext('2d');

  /* ── أسماء عامة ───────────────────────────────────────────── */
  window.X = X;
  window.VF = new Image();
  window.PRS = new Image();
  window.PRS_OK = false;
  window.THEME_RAW = {};
  window.SCENES = null;

  window.rr = function (x, y, w, h, r) {
    r = Math.max(0, Math.min(r, w / 2, h / 2));
    X.beginPath();
    X.moveTo(x + r, y);
    X.lineTo(x + w - r, y); X.arcTo(x + w, y, x + w, y + r, r);
    X.lineTo(x + w, y + h - r); X.arcTo(x + w, y + h, x + w - r, y + h, r);
    X.lineTo(x + r, y + h); X.arcTo(x, y + h, x, y + h - r, r);
    X.lineTo(x, y + r); X.arcTo(x, y, x + r, y, r);
    X.closePath();
  };

  window.R_FULL = function () {
    if (VF.naturalWidth) X.drawImage(VF, 0, 0, W, H);
  };

  /* ── أدوات داخلية ─────────────────────────────────────────── */
  const clamp01 = v => Math.max(0, Math.min(1, v));
  const prog = (t, a, b) => clamp01((t - a) / (b - a));
  const outCubic = k => 1 - Math.pow(1 - k, 3);
  const outBack = k => { const c = 1.6; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); };
  const warned = new Set();
  function warn(msg) { if (!warned.has(msg)) { warned.add(msg); console.warn('[engine] ' + msg); } }
  function rgba(hex, a) {
    const h = String(hex || '#000').replace('#', '');
    const f = h.length === 3 ? h.split('').map(c => c + c).join('') : h;
    const n = parseInt(f, 16);
    return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`;
  }
  function luminance(hex) {
    const h = String(hex || '#000').replace('#', ''); const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
    const ch = [n >> 16 & 255, n >> 8 & 255, n & 255].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); });
    return .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2];
  }
  const ARABIC = /[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]/;
  const LATIN = /[A-Za-z0-9]/;

  /* ── الأرقام ما تنقلبش في النص العربي ───────────────────────
     «25–30» و«-5» و«1,000$» و«+20%» تنرسم زي ما تنكتب. كل رقم (مع علاماته) يتعزل باتجاه LTR
     (LRI…PDI)، وهذا ينطبق تلقائيًا على كل fillText/strokeText/measureText في الكابشن والمشاهد. */
  /* كتلة لاتينية/رقمية وحدة: إشارة اختيارية + حروف وأرقام وعلاماتها، وشرطة بين جزئين (25–30، GPT-4) */
  const NUM = /(?<![A-Za-z0-9\u0660-\u0669])[+\-\u2212]?[$€£]?[A-Za-z0-9\u0660-\u0669][A-Za-z0-9\u0660-\u0669.,:/×%\u066A$€£]*(?:[\u2013\u2014\-\u2212][A-Za-z0-9\u0660-\u0669][A-Za-z0-9\u0660-\u0669.,:/×%\u066A$€£]*)*/g;
  const LRI = '\u2066', PDI = '\u2069';
  const isolate = str => (typeof str === 'string' && /[0-9\u0660-\u0669]/.test(str) && !str.includes(LRI))
    ? str.replace(NUM, m => /[0-9\u0660-\u0669]/.test(m) ? LRI + m + PDI : m) : str;
  const P = CanvasRenderingContext2D.prototype;
  ['fillText', 'strokeText', 'measureText'].forEach(fn => {
    const orig = P[fn];
    if (orig.__salah) return;
    const wrapped = function (text, ...rest) { return orig.call(this, isolate(text), ...rest); };
    wrapped.__salah = true; P[fn] = wrapped;
  });

  /* ── واجهة المشاهد ───────────────────────────────────────── */
  const readyFns = [];
  const layers = { video: [], overlay: [], top: [] };
  let caps = { total: 0, cards: [] };
  let started = false;

  const MV = window.MV = {
    cards: [], total: 0, t: 0, fps: 30,
    ready(fn) { if (started) fn(); else readyFns.push(fn); },
    scene(name, fn, layer) {
      const key = layer === 'video' ? 'video' : layer === 'top' ? 'top' : 'overlay';
      const list = layers[key]; const i = list.findIndex(l => l.name === name);
      if (i >= 0) list[i].fn = fn; else list.push({ name, fn });
    },
    wordTime(c, w) {
      const card = caps.cards[c];
      if (!card) { warn(`wordTime: كرت ${c} مش موجود (عدد الكروت ${caps.cards.length})`); return { s: 1e9, e: 1e9 }; }
      const i = w < 0 ? card.w.length + w : w;
      const word = card.w[i];
      if (!word) { warn(`wordTime: كلمة ${w} مش موجودة في كرت ${c} (فيه ${card.w.length})`); return { s: card.s, e: card.e }; }
      return { s: word.s, e: word.e };
    },
    lineSpan(c) {
      const card = caps.cards[c];
      if (!card) { warn(`lineSpan: كرت ${c} مش موجود`); return { s: 1e9, e: 1e9 }; }
      return { s: card.s, e: card.e };
    },
    cardAt(t) { return caps.cards.findIndex(c => t >= c.s && t < c.e); },
    isolate,
    warn
  };

  /* ── الشخص والراس ────────────────────────────────────────────
     MV.person(s, cx, cy)  يعاود يرسم الشخص المقصوص فوق أي شي انرسم وراه (لحظات العمق).
     MV.headSpan(y0, y1)   أعرض امتداد للشخص بين سطرين (من القناع نفسه، كل فريم) → {x0, x1, cx, w} أو null. */
  const MASK = { src: null, rows: null, S: 4 };
  /* لكل سطر في القناع: المقاطع المتصلة [من، لين]. القصّ أحيانًا يمسك حاجات جنب الشخص (عمود الباب، الشباك)،
     فنتبعوا المقطع المتصل بالجسم بس: نبدأ من الجسم تحت، ونطلعوا سطر سطر على المقطع اللي يلمس اللي تحته. */
  function maskRows() {
    if (!PRS_OK || !PRS.naturalWidth) return null;
    const src = PRS.getAttribute('src');
    if (MASK.src === src) return MASK.rows;
    const S = MASK.S, w = W / S, h = H / S;
    const c = MASK.cv || (MASK.cv = Object.assign(document.createElement('canvas'), { width: w, height: h }));
    const g = c.getContext('2d', { willReadFrequently: true });
    g.clearRect(0, 0, w, h); g.drawImage(PRS, 0, 0, w, h);
    const d = g.getImageData(0, 0, w, h).data, runs = new Array(h);
    let mx = 0, mw = 0;
    for (let y = 0; y < h; y++) {
      const r = []; let a = -1;
      for (let x = 0; x <= w; x++) {
        const on = x < w && d[(y * w + x) * 4 + 3] > 110;
        if (on && a < 0) a = x; else if (!on && a >= 0) { if (x - a > 2) r.push([a, x]); a = -1; }
      }
      runs[y] = r;
      if (y > h * .7) r.forEach(([p, q]) => { mx += (p + q) / 2 * (q - p); mw += q - p; });   // مركز الجسم من تحت
    }
    const rows = new Array(h).fill(null);
    let prev = mw ? [mx / mw - 1, mx / mw + 1] : null, miss = 0, found = false;
    if (!prev) {                                       // ما فيش جسم تحت (لقطة قريبة): أعرض مقطع في النص
      for (let y = h - 1; y >= 0 && !prev; y--) if (runs[y].length) { const r = runs[y].reduce((a, b) => (b[1] - b[0] > a[1] - a[0] ? b : a)); prev = r; }
    }
    for (let y = h - 1; y >= 0 && prev; y--) {
      const touch = runs[y].filter(([p, q]) => q >= prev[0] - 3 && p <= prev[1] + 3);
      if (!touch.length) { if (found && ++miss > 6) break; continue; }   // فراغ صغير في القناع ما يقطعش التتبع
      miss = 0; found = true;
      const p = Math.min(...touch.map(r => r[0])), q = Math.max(...touch.map(r => r[1]));
      rows[y] = [p * S, q * S]; prev = [p, q];
    }
    MASK.src = src; MASK.rows = rows; return rows;
  }
  MV.person = function (s = 1, cx = 540, cy = 960) {
    if (!PRS_OK || !PRS.naturalWidth) return false;
    X.save(); X.translate(cx, cy); X.scale(s, s); X.translate(-cx, -cy); X.drawImage(PRS, 0, 0, W, H); X.restore(); return true;
  };
  MV.headSpan = function (y0, y1) {
    const rows = maskRows(); if (!rows) return null;
    let a = 1e9, b = -1e9;
    for (let y = Math.max(0, Math.floor(y0 / MASK.S)); y <= Math.min(rows.length - 1, Math.ceil(y1 / MASK.S)); y++)
      if (rows[y]) { a = Math.min(a, rows[y][0]); b = Math.max(b, rows[y][1]); }
    return b < 0 ? null : { x0: a, x1: b, cx: (a + b) / 2, w: b - a };
  };
  MV.headTop = function () { const rows = maskRows(); if (!rows) return null; const i = rows.findIndex(r => r); return i < 0 ? null : i * MASK.S; };

  /* ── كلمة ورا الراس بالكشيدة ─────────────────────────────────
     الراس يغطي «مدّة» الكشيدة بس، وعمره ما ياكل حرف ولا نقطة. المحرّك يختار مفصل بين حرفين يتّصلوا
     (أقرب للنص)، ويحسب كم ـ يحتاج من عرض الراس الحقيقي، ويحرّك الكلمة مع الراس.
     لو الكلمة ما فيهاش حرفين يتّصلوا (زي «ورد»)، تتقسم عند حرف ما يتّصلش وتنفتح فجوة بدل الكشيدة.
     MV.headWord(t, 'سلسلة', { y, size, weight, family, fill, stroke, strokeW, alpha, margin, glow, person:true }) */
  const NONJOIN = 'اأإآٱدذرزوؤةىء';
  const isAr = ch => /[ؠ-يٱ-ۓ]/.test(ch);
  function joints(word) {            // كل المفاصل الممكنة: كشيدة بين حرفين يتّصلوا، أو فجوة عند حرف ما يتّصلش
    const out = [];
    for (let i = 0; i < word.length - 1; i++) {
      if (!isAr(word[i]) || !isAr(word[i + 1])) continue;
      out.push({ i, tatweel: !NONJOIN.includes(word[i]) });
    }
    if (!out.length) out.push({ i: Math.max(0, Math.floor(word.length / 2) - 1), tatweel: false });
    return out;
  }
  function layoutJoint(word, j, need) {
    const R = word.slice(0, j.i + 1), L = word.slice(j.i + 1);
    if (j.tatweel) {
      const tw = X.measureText('ـ').width, n = Math.max(2, Math.ceil(need / tw));
      const rW = X.measureText(R + 'ـ').width - tw;
      const run = X.measureText(R + 'ـ'.repeat(n + 1)).width - X.measureText(R + 'ـ').width;
      const text = R + 'ـ'.repeat(n) + L, total = X.measureText(text).width;
      return { parts: [text], rW, run, lW: total - rW - run };
    }
    return { parts: [R, L], rW: X.measureText(R).width, run: need, lW: X.measureText(L).width };
  }
  const HW = {};
  /* أول فريم للكلمة يقرّر المفصل والحجم (ثابتين للحظة كلها)، وبعدها الكلمة تمشي مع الراس بس */
  function fitHeadWord(word, o, span, t) {
    const fam = o.family || THEME_RAW.font || 'Cairo', weight = o.weight || 900, size0 = o.size || 130;
    const key = word + '|' + weight + '|' + size0 + '|' + fam;
    let old = HW[key];
    if (old && Math.abs(t - old.lastT) > .5) old = null;          // لحظة جديدة (قفزة في الوقت): نعاود نقرّر
    const margin = s => (o.margin != null ? o.margin : s * .22);
    if (old && old.run >= span.w + margin(old.size) * 2) { old.lastT = t; return old; }
    if (old) {                                        // الراس كبر: نفس المفصل ونفس الحجم، نطوّلوا الكشيدة بس
      X.font = old.font;
      const F = layoutJoint(word, old.j, (span.w + margin(old.size) * 2) * 1.12);
      return (HW[key] = Object.assign(F, { j: old.j, size: old.size, font: old.font, over: old.over, span: span.w, lastT: t }));
    }
    let best = null;
    for (const k of [1, .9, .8, .7, .6]) {
      const size = Math.round(size0 * k);
      X.font = `${weight} ${size}px ${fam}`;
      const need = (Math.max(span.w, old ? old.span : 0) + margin(size) * 2) * 1.12;  // 12% زيادة باش الراس يقدر يتحرك
      for (const j of joints(word)) {
        const F = layoutJoint(word, j, need);
        const xR = span.cx + F.run / 2 + F.rW, xL = xR - F.rW - F.run - F.lW;
        const over = Math.max(0, xR - (W - 24)) + Math.max(0, 24 - xL);
        const score = over * 10 + (j.tatweel ? 0 : 60) + Math.abs(F.rW - F.lW) * .15 + (1 - k) * 400;
        if (!best || score < best.score) best = Object.assign(F, { j, size, font: X.font, score, over, span: span.w });
      }
      if (best && best.over === 0) break;
    }
    if (best.over > 0) warn(`headWord: «${word}» ما تساعش جنب الراس حتى بأصغر حجم — اختار كلمة أقصر`);
    best.lastT = t;
    return (HW[key] = best);
  }
  MV.headWord = function (t, word, o = {}) {
    const size0 = o.size || 130;
    const y = o.y != null ? o.y : (MV.headTop() || 700) + size0 * .3;   // على قمّة الراس: أضيق من الكاب والودنين
    const span = MV.headSpan(y - size0 * .35, y + size0 * .3);            // جسم الحروف بس، بلا الذيول
    if (!span) { warn('headWord: ما فيش شخص مقصوص في الفريم هذا — شغّل masks للمدى هذا'); return false; }
    X.save();
    const F = fitHeadWord(word, o, span, t);
    X.font = F.font; X.direction = 'rtl'; X.textAlign = 'right'; X.textBaseline = 'middle';
    let xR = span.cx + F.run / 2 + F.rW;
    /* لو الراس تحرّك والكلمة بدت تطلع برّا، نزحزحوها داخل هامش الكشيدة بس (الحروف عمرها ما تدخل تحت الراس) */
    const slack = Math.max(0, (F.run - span.w) / 2 - F.size * .06);
    const xL = xR - F.rW - F.run - F.lW;
    if (xR > W - 24) xR -= Math.min(slack, xR - (W - 24));
    else if (xL < 24) xR += Math.min(slack, 24 - xL);
    /* لو ما زالت تطلع: نصغّروها شوية حول الراس (الكشيدة تقعد أعرض من الراس دايمًا) */
    const hc = xR - F.rW - F.run / 2, eR = xR - hc, eL = hc - (xR - F.rW - F.run - F.lW);
    let k = Math.min(1, (W - 24 - hc) / eR, (hc - 24) / eL);
    k = Math.max(k, (span.w + 8) / F.run, .6);
    if (k < 1) { X.translate(hc, y); X.scale(k, k); X.translate(-hc, -y); }
    const size = F.size;
    X.globalAlpha = o.alpha != null ? o.alpha : 1;
    const draw = fn => { if (F.parts.length === 1) fn(F.parts[0], xR); else { fn(F.parts[0], xR); fn(F.parts[1], xR - F.rW - F.run); } };
    if (o.glow) { X.shadowColor = o.glow; X.shadowBlur = size * .45; draw((s, x) => { X.fillStyle = o.glow; X.fillText(s, x, y); }); X.shadowColor = 'transparent'; }
    if (o.stroke !== false) { X.lineJoin = 'round'; X.lineWidth = o.strokeW || size * .15; X.strokeStyle = o.stroke || rgba(THEME_RAW.tealDeep || INK, .95); draw((s, x) => X.strokeText(s, x, y)); }
    X.fillStyle = o.fill || THEME_RAW.cream || '#fff'; draw((s, x) => X.fillText(s, x, y));
    X.restore();
    if (o.person !== false) MV.person();
    return { xR, y, span, run: F.run, size };
  };

  /* ── كلمة مضيئة تنوّر المكان ─────────────────────────────────
     الغرفة تغمق، والكلمة ورا الراس تولّع بلونها وتنوّر الجدار حواليها، والشخص يقعد قدّامها أوضح من الغرفة.
     MV.glowWord(t, 'فكرة', { start, end, y, size, color, dim }) — ارسمها في طبقة 'video'. */
  MV.glowWord = function (t, word, o = {}) {
    const s0 = o.start != null ? o.start : 0, s1 = o.end != null ? o.end : 1e9;
    if (t < s0 - .05 || t > s1 + .45) return false;
    const kin = outCubic(prog(t, s0, s0 + .35)), kout = prog(t, s1, s1 + .4), k = kin * (1 - kout);
    if (k <= 0) return false;
    const col = o.color || ACC, size = o.size || 140;
    const y = o.y != null ? o.y : (MV.headTop() || 700) + size * .3;
    const span = MV.headSpan(y - size * .35, y + size * .3);
    const cx = span ? span.cx : 540;
    const flick = 1 + .04 * Math.sin(t * 23) * Math.sin(t * 7.3);       // رجفة ضو خفيفة
    X.save();
    X.fillStyle = `rgba(4,6,10,${(o.dim != null ? o.dim : .5) * k})`; X.fillRect(0, 0, W, H);   // الغرفة تغمق
    X.globalCompositeOperation = 'lighter';
    const r = size * 4.2 * (.85 + .15 * kin);
    const g = X.createRadialGradient(cx, y, size * .3, cx, y, r);
    g.addColorStop(0, rgba(col, .55 * k * flick)); g.addColorStop(.35, rgba(col, .22 * k)); g.addColorStop(1, rgba(col, 0));
    X.fillStyle = g; X.fillRect(0, 0, W, H);
    X.restore();
    MV.headWord(t, word, { y, size, alpha: k, fill: '#FFFFFF', stroke: false, glow: rgba(col, .95), person: false, family: o.family, weight: o.weight });
    /* الشخص: نرجّعه بإضاءة أقل غمق من الغرفة، وحافة ضو خفيفة بلون الكلمة من فوق */
    if (PRS_OK && PRS.naturalWidth) {
      MV.person();
      X.save(); X.fillStyle = `rgba(4,6,10,${.22 * k})`; X.globalCompositeOperation = 'source-over';
      const pc = MASK.pc || (MASK.pc = Object.assign(document.createElement('canvas'), { width: W, height: H }));
      const pg = pc.getContext('2d'); pg.globalCompositeOperation = 'source-over'; pg.clearRect(0, 0, W, H); pg.drawImage(PRS, 0, 0, W, H);
      pg.globalCompositeOperation = 'source-atop'; pg.fillStyle = `rgba(4,6,10,${.22 * k})`; pg.fillRect(0, 0, W, H);
      const rim = pg.createRadialGradient(cx, y, size * .5, cx, y, size * 3); rim.addColorStop(0, rgba(col, .28 * k)); rim.addColorStop(1, rgba(col, 0));
      pg.fillStyle = rim; pg.fillRect(0, 0, W, H);
      X.drawImage(pc, 0, 0); X.restore();
    }
    return true;
  };

  /* ── قائمة تنكشف ──────────────────────────────────────────────
     كرت غامق بإطار بلون التمييز، بنوده مخفية تحت أشرطة، وكل بند ينكشف لحظة ما المتكلم ينطق كلمته،
     وشريط تمييز يمشي للبند الحالي. البنود: [{t:'Vera Health', at: MV.wordTime(6,2).s}, …]
     MV.list(t, items, { title, start, end, y, w, x, num:true, sub }) — ارسمها في الطبقة العادية. */
  MV.list = function (t, items, o = {}) {
    const start = o.start != null ? o.start : (items[0] ? items[0].at - .5 : 0);
    const end = o.end != null ? o.end : 1e9;
    if (t < start || t > end + .4) return false;
    const kin = outBack(prog(t, start, start + .4)), kout = outCubic(prog(t, end, end + .35));
    const a = clamp01(prog(t, start, start + .25)) * (1 - kout);
    if (a <= 0) return false;
    const fam = THEME_RAW.font || 'Cairo', n = items.length;
    const hasSub = items.some(it => it.sub);
    const w = o.w || 860, rowH = o.rowH || (hasSub ? 138 : 112), padY = 36, titleH = o.title ? 96 : 0;
    const h = padY * 2 + titleH + n * rowH;
    const cx = o.x || W / 2, top = (o.y != null ? o.y : 210);
    const deep = THEME_RAW.tealDeep || INK, cream = THEME_RAW.cream || '#fff';
    X.save();
    X.globalAlpha = a;
    const sc = .9 + .1 * kin - .06 * kout;
    X.translate(cx, top + h / 2); X.scale(sc, sc); X.translate(-cx, -(top + h / 2));
    const x0 = cx - w / 2;
    X.shadowColor = 'rgba(0,0,0,.35)'; X.shadowBlur = 40; X.shadowOffsetY = 16;
    X.fillStyle = rgba(deep, .93); rr(x0, top, w, h, 30); X.fill();
    X.shadowColor = 'transparent';
    X.lineWidth = 4; X.strokeStyle = ACC; rr(x0 + 8, top + 8, w - 16, h - 16, 24); X.stroke();
    X.direction = 'rtl'; X.textBaseline = 'middle';
    if (o.title) {
      X.font = `900 54px ${fam}`; X.textAlign = 'center'; X.fillStyle = ACC;
      X.fillText(o.title, cx, top + padY + titleH / 2 - 6);
      X.fillStyle = rgba(cream, .18); X.fillRect(x0 + 60, top + padY + titleH - 8, w - 120, 2);
    }
    /* البند الحالي = آخر بند انقال */
    let cur = -1; items.forEach((it, i) => { if (t >= it.at) cur = i; });
    if (cur >= 0) {                                   // شريط التمييز يمشي بنعومة بين البنود
      const prevAt = cur > 0 ? items[cur].at : items[0].at;
      const mv = outCubic(prog(t, prevAt, prevAt + .28));
      const fromY = cur > 0 ? cur - 1 : 0, yy = fromY + (cur - fromY) * mv;
      const by = top + padY + titleH + yy * rowH + 10;
      X.fillStyle = rgba(ACC, .17); rr(x0 + 28, by, w - 56, rowH - 20, 18); X.fill();
      X.fillStyle = ACC; rr(x0 + w - 36, by + 14, 7, rowH - 48, 4); X.fill();
    }
    items.forEach((it, i) => {
      const ry = top + padY + titleH + i * rowH + rowH / 2;
      const right = x0 + w - 60;
      const shown = t >= it.at, k = outCubic(prog(t, it.at, it.at + .32));
      /* الرقم */
      if (o.num !== false) {
        const pop = shown ? 1 + .25 * (1 - outBack(prog(t, it.at, it.at + .3))) : 1;
        X.save(); X.translate(right - 26, ry); X.scale(pop, pop);
        X.fillStyle = shown ? ACC : rgba(cream, .14); X.beginPath(); X.arc(0, 0, 30, 0, 7); X.fill();
        X.font = `900 34px Inter`; X.textAlign = 'center'; X.direction = 'ltr'; X.fillStyle = shown ? ON_ACC : rgba(cream, .5);
        X.fillText(String(i + 1), 0, 2); X.restore();
      }
      const tx = right - (o.num !== false ? 80 : 0), tw = w - 140 - (o.num !== false ? 60 : 0);
      X.font = `800 ${it.size || 50}px ${fam}`; X.textAlign = 'right'; X.direction = 'rtl';
      const textW = Math.min(tw, X.measureText(it.t).width);
      /* الغطاء: شريط باهت مكان النص قبل ما ينقال */
      const ty = it.sub ? ry - 16 : ry + 2;
      let subW = 0; if (it.sub) { X.font = `600 32px ${fam}`; subW = Math.min(tw, X.measureText(it.sub).width); X.font = `800 ${it.size || 50}px ${fam}`; }
      const revW = Math.max(textW, subW);
      if (k < 1) { X.fillStyle = rgba(cream, .13); rr(tx - textW * (1 - k), ty - 18, textW * (1 - k), 36, 18); X.fill(); }
      if (k > 0) {
        X.save(); X.beginPath(); X.rect(tx - revW * k - 6, ry - rowH / 2, revW * k + 12, rowH); X.clip();
        X.fillStyle = i === cur ? '#FFFFFF' : rgba(cream, .92); X.fillText(it.t, tx, ty, tw);
        if (it.sub) { X.font = `600 32px ${fam}`; X.fillStyle = rgba(cream, .62); X.fillText(it.sub, tx, ry + 30, tw); }
        X.restore();
        /* لمعة تمر على النص لحظة الانكشاف */
        if (k < 1) { const gx = tx - revW * k; const g = X.createLinearGradient(gx - 40, 0, gx + 40, 0);
          g.addColorStop(0, rgba(ACC, 0)); g.addColorStop(.5, rgba(ACC, .9)); g.addColorStop(1, rgba(ACC, 0));
          X.fillStyle = g; X.fillRect(gx - 40, ry - rowH / 2 + 14, 80, rowH - 28); }
      }
    });
    X.restore();
    return true;
  };

  /* ── الصور (لقطات الأدوات وغيرها) ────────────────────────────
     MV.preload(['shot.png', …]) في MV.ready: المحرّك يستنّى الصور قبل أول فريم.
     MV.image(src) يرجّع الصورة (أو null لو مازالت تتحمّل / ما لقاهاش). المسار من مجلد الشغل. */
  const IMGS = {};
  MV.image = function (src) {
    if (!src) return null;
    let e = IMGS[src];
    if (!e) {
      const im = new Image();
      e = IMGS[src] = { im, ok: false };
      e.p = new Promise(res => { im.onload = () => { e.ok = true; res(true); }; im.onerror = () => { warn(`الصورة ${src} ما تحمّلتش`); res(false); }; });
      im.src = src;
    }
    return e.ok ? e.im : null;
  };
  MV.preload = function (list) { (Array.isArray(list) ? list : [list]).forEach(s => MV.image(s)); };
  const imagesReady = () => Promise.all(Object.values(IMGS).map(e => e.p));

  /* ── نبض الصوت ───────────────────────────────────────────────
     voice.json (من run.sh voice) = علو صوت المتكلم لكل فريم 0..1، وصفر في السكتات.
     MV.level(t) → 0..1 في اللحظة t. بلا voice.json = صفر دايمًا (الرسم يقعد واقف، ما نخترعوش حركة). */
  let VOICE = null;
  MV.level = function (t) {
    if (!VOICE) { warn('ما فيش voice.json — شغّل bash run.sh voice'); return 0; }
    const f = t * VOICE.fps, i = Math.floor(f), v = VOICE.v;
    if (f < 0 || i >= v.length) return 0;
    const a = v[i], b = i + 1 < v.length ? v[i + 1] : a;
    return a + (b - a) * (f - i);
  };

  /* ── صوتك يرسم ───────────────────────────────────────────────
     شكل يتحرك مع صوت المتكلم الحقيقي. ثلاث أشكال:
       'halo'  (الافتراضي) هالة أشعة حوالين الراس، ورا الشخص. عقرب يدور ويكتب الصوت في الهالة،
               والأشعة تبهت كل ما يبعد عليها العقرب — فالكلام يبان «يلف» حوالين الراس. ارسمها في طبقة 'video'.
       'strip' شريط أعمدة: الصوت الجديد يدخل من اليمين ويمشي لليسار (زي الكتابة العربية) ويبهت.
       'line'  خط موجة ناعم بنفس الاتجاه، مع صداه.
     MV.voice(t, { shape, start, end, x, y, r, w, h, n, span, gain, color, color2, person:true }) */
  MV.voice = function (t, o = {}) {
    const start = o.start != null ? o.start : 0, end = o.end != null ? o.end : 1e9;
    if (t < start || t > end + .35) return;
    const kin = outBack(prog(t, start, start + .45)), kout = 1 - outCubic(prog(t, end, end + .35)), A = clamp01(prog(t, start, start + .25)) * kout;
    if (A <= .002) return;
    const shape = o.shape || 'halo', span = o.span || 1.6, gain = o.gain || 1;
    const col = o.color || ACC, col2 = o.color2 || THEME_RAW.cream || '#FFFFFF';
    const lv = ago => clamp01(MV.level(t - ago) * gain);
    X.save(); X.globalAlpha *= A; X.lineCap = 'round';

    if (shape === 'halo') {
      const top = MV.headTop(), hs = top != null ? MV.headSpan(top + 40, top + 260) : null;
      const cx = o.x != null ? o.x : (hs ? hs.cx : 540);
      const r = o.r || (hs ? Math.max(150, hs.w * .62) : 190);
      const cy = o.y != null ? o.y : (top != null ? top + r * .78 : 620);
      const n = o.n || 64, len = o.h || 150, turn = span;          // العقرب يكمّل دورة كل span ثانية
      const hand = ((t - start) / turn) % 1;
      X.translate(cx, cy); X.scale(.85 + .15 * kin, .85 + .15 * kin);
      X.shadowColor = rgba(col, .8); X.shadowBlur = 18;
      for (let k = 0; k < n; k++) {
        const u = k / n, age = ((hand - u) % 1 + 1) % 1;            // كم من دورة فاتت على الشعاع هذا
        const v = lv(age * turn), fadeA = Math.pow(1 - age, 1.6);
        const a = u * Math.PI * 2 - Math.PI / 2, c = Math.cos(a), s = Math.sin(a);
        const L = 8 + len * v, r0 = r + 6;
        X.globalAlpha = A * (.18 + .82 * fadeA);
        X.strokeStyle = age < .04 ? col2 : col;
        X.lineWidth = Math.max(4, Math.PI * 2 * r / n * .5);
        X.beginPath(); X.moveTo(c * r0, s * r0); X.lineTo(c * (r0 + L), s * (r0 + L)); X.stroke();
      }
      X.shadowBlur = 0; X.globalAlpha = A * (.25 + .5 * lv(0));
      X.strokeStyle = col2; X.lineWidth = 3; X.beginPath(); X.arc(0, 0, r - 4, 0, Math.PI * 2); X.stroke();
      X.restore();
      if (o.person !== false) MV.person();
      return;
    }

    const w = o.w || 860, h = o.h || 260, cx = o.x != null ? o.x : 540, cy = o.y != null ? o.y : 420;
    X.translate(cx, cy); X.scale(.9 + .1 * kin, .9 + .1 * kin);
    if (shape === 'strip') {
      const n = o.n || 40, step = w / n, bw = step * .56;
      for (let k = 0; k < n; k++) {                                  // k=0 أقصى اليمين = توا
        const age = k / (n - 1), v = lv(age * span), hh = 5 + h / 2 * v;
        const x = w / 2 - step / 2 - k * step;
        X.globalAlpha = A * (1 - .75 * age);
        X.strokeStyle = k < 2 ? col2 : col; X.lineWidth = bw;
        X.beginPath(); X.moveTo(x, -hh); X.lineTo(x, hh); X.stroke();
      }
    } else {
      const N = 90, path = (amp, ph) => {
        X.beginPath();
        for (let i = 0; i <= N; i++) {
          const u = i / N, age = u * span, x = w / 2 - u * w, env = Math.sin(Math.PI * Math.min(1, u * 1.15 + .02));
          const y = Math.sin(u * 22 - t * 6 + ph) * (h / 2) * amp * (.03 + lv(age)) * env;
          i ? X.lineTo(x, y) : X.moveTo(x, y);
        }
        X.stroke();
      };
      X.lineJoin = 'round';
      X.globalAlpha = A * .35; X.strokeStyle = col2; X.lineWidth = 3; path(.55, 1.7); path(.35, 3.9);
      X.globalAlpha = A; X.shadowColor = rgba(col, .7); X.shadowBlur = 16; X.strokeStyle = col; X.lineWidth = 8; path(1, 0);
    }
    X.restore();
  };

  /* ── حروف ترسم الصورة ────────────────────────────────────────
     الصورة (لقطة أداة، أو فريم الفيديو نفسه) تنبني من حروف عربية وأرقام تتبدّل، داخل كرت غامق:
     المكان الفاتح حرف مليان، والغامق حرف خفيف، فالصورة تبان من بعيد. الحروف تتجمّع من النص للأطراف،
     وبعدها موجة من اليمين لليسار تكشف الصورة الحقيقية، والحرف اللي ينقلب ياخذ لون التمييز.
     MV.glyphs(t, 'shot.png' | 'video', { start, done, reveal, rdur, end, x, y, w, h, cell, chars, radius, invert })
       invert:true للقطات الفاتحة (صفحة بيضاء): الغامق يصير حرف مليان، فالكتابة والأزرار تبان.
       done = وقت اكتمال الحروف (الافتراضي start+1.1) · reveal = بداية الانكشاف (false = تقعد حروف) · rdur = مدة الموجة.
     الصورة لازم تكون في MV.preload. صوت مقترح في sfx.json: whoosh عند reveal. */
  const GL = {};
  function glyphSet(chars, fam, cell) {
    const key = chars + '|' + fam + '|' + cell;
    if (GL[key]) return GL[key];
    const gs = Math.ceil(cell * 1.6), c = document.createElement('canvas'); c.width = c.height = gs;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.font = `900 ${Math.round(gs * .72)}px ${fam}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#fff';
    const list = Array.from(new Set(Array.from(chars))).filter(ch => ch.trim()).map(ch => {
      g.clearRect(0, 0, gs, gs); g.fillText(ch, gs / 2, gs / 2);
      const d = g.getImageData(0, 0, gs, gs).data; let ink = 0; for (let i = 3; i < d.length; i += 4) ink += d[i];
      return { ch, ink };
    }).sort((a, b) => a.ink - b.ink);
    const mx = list[list.length - 1].ink || 1; list.forEach(e => { e.ink /= mx; });
    return (GL[key] = list);
  }
  const hash = (a, b) => { const s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); };
  MV.glyphs = function (t, src, o = {}) {
    const start = o.start != null ? o.start : 0, end = o.end != null ? o.end : 1e9;
    if (t < start || t > end + .35) return;
    const live = src === 'video', im = live ? (VF.naturalWidth ? VF : null) : MV.image(src);
    if (!im) { if (!live) warn(`glyphs: ${src} مش جاهزة — حطها في MV.preload`); return; }
    const done = o.done != null ? o.done : start + 1.1, reveal = o.reveal === false ? null : (o.reveal != null ? o.reveal : done + .6);
    const rdur = o.rdur || .9, cell = o.cell || 24, fam = o.family || THEME_RAW.font || 'Tajawal';
    const iw = live ? W : im.naturalWidth, ih = live ? H : im.naturalHeight;
    const w = o.w || 840, h = o.h || Math.min(1100, w * ih / iw), x0 = (o.x != null ? o.x : 540) - w / 2, y0 = (o.y != null ? o.y : 560) - h / 2;
    const cols = Math.max(6, Math.round(w / cell)), rows = Math.max(4, Math.round(h / (cell * 1.25))), cw = w / cols, ch = h / rows;
    const set = glyphSet(o.chars || 'ابتثجحخدذرزسشصضطظعغفقكلمنهوي٠١٢٣٤٥٦٧٨٩', fam, cell);
    const kout = 1 - outCubic(prog(t, end, end + .35)), rad = o.radius != null ? o.radius : 22;

    /* عيّنة: بكسل لكل خانة (الصورة الثابتة مرة وحدة، والفيديو كل فريم) */
    const sk = (live ? 'video@' + t : src) + '|' + cols + 'x' + rows;
    let S = GL.sample;
    if (!S || S.key !== sk) {
      const c = (S && S.cv) || document.createElement('canvas'); c.width = cols; c.height = rows;
      const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high';
      g.clearRect(0, 0, cols, rows); g.drawImage(im, 0, 0, cols, rows);
      const d = g.getImageData(0, 0, cols, rows).data, lum = new Float32Array(cols * rows);
      let lo = 1, hi = 0;
      for (let i = 0; i < lum.length; i++) { const v = (.299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2]) / 255; lum[i] = v; lo = Math.min(lo, v); hi = Math.max(hi, v); }
      const rg = Math.max(.08, hi - lo); for (let i = 0; i < lum.length; i++) lum[i] = (lum[i] - lo) / rg;
      S = GL.sample = { key: sk, cv: c, lum };
    }

    X.save(); X.globalAlpha *= kout;
    const kin = outCubic(prog(t, start, start + .35));
    X.translate(540, y0 + h / 2); X.scale(.94 + .06 * kin, .94 + .06 * kin); X.translate(-540, -(y0 + h / 2));
    X.globalAlpha *= kin;
    X.shadowColor = 'rgba(0,0,0,.35)'; X.shadowBlur = 30; X.shadowOffsetY = 12;
    X.fillStyle = rgba(THEME_RAW.tealDeep || INK, .94); rr(x0 - 14, y0 - 14, w + 28, h + 28, rad); X.fill();
    X.shadowColor = 'transparent';

    const midX = (cols - 1) / 2, midY = (rows - 1) / 2, far = Math.hypot(midX, midY) || 1;
    const fg = THEME_RAW.cream || '#FFFFFF', open = [];
    X.font = `900 ${Math.round(ch * .8)}px ${fam}`; X.textAlign = 'center'; X.textBaseline = 'middle'; X.direction = 'rtl';
    const base = X.globalAlpha, G = set.length;
    for (let r = 0; r < rows; r++) for (let q = 0; q < cols; q++) {
      const i = r * cols + q, v = o.invert ? 1 - S.lum[i] : S.lum[i];
      const born = start + (done - start) * (.8 * Math.hypot(q - midX, r - midY) / far + .2 * hash(q, r));
      if (t < born) continue;
      const flip = reveal == null ? 1e9 : reveal + rdur * (.85 * (cols - 1 - q) / cols + .15 * hash(r, q));
      if (t >= flip + .12) { open.push(q, r); continue; }
      const fresh = t < born + .22, edge = t >= flip - .18;
      /* الحرف حسب الإضاءة، ويتبدّل مع جيرانه في نفس الدرجة */
      const band = Math.min(G - 1, Math.floor(v * G)), wob = Math.floor(hash(q + Math.floor(t * (3 + 5 * hash(q, r))), r) * 3) - 1;
      const g = fresh || edge ? set[Math.floor(hash(q * 3 + Math.floor(t * 20), r) * G)] : set[Math.max(0, Math.min(G - 1, band + wob))];
      X.globalAlpha = base * clamp01((t - born) / .2) * (t >= flip ? 1 - (t - flip) / .12 : 1) * (fresh || edge ? 1 : .08 + .92 * Math.pow(v, 1.4));
      X.fillStyle = fresh || edge ? ACC : fg;
      X.fillText(g.ch, x0 + (q + .5) * cw, y0 + (r + .55) * ch);
    }
    if (open.length) {                                    // الخانات اللي انكشفت: الصورة الحقيقية
      X.globalAlpha = base; X.save(); X.beginPath();
      for (let k = 0; k < open.length; k += 2) X.rect(x0 + open[k] * cw - .5, y0 + open[k + 1] * ch - .5, cw + 1, ch + 1);
      X.clip(); X.save(); rr(x0, y0, w, h, Math.max(0, rad - 10)); X.clip(); X.drawImage(im, x0, y0, w, h); X.restore(); X.restore();
    }
    X.restore();
  };

  /* ── التوقيت الحي (2.3) ──────────────────────────────────────
     الحركة تبان حيّة لما يكون فيها نيّة قبلها (رجعة صغيرة)، ووصول فيه زيادة خفيفة، وهدوء في الآخر.
     كل فيديو ياخذ «مزاج» واحد، والمحرّك يطبّقه على كل حركة تستعمل الأدوات هذي:
       'deep'   العقلية والتأمل ولحظات العمق: بلا رجعة وبلا زيادة، وأبطأ شوية
       'clean'  الافتراضي: زيادة خفيفة جدًا، بلا رجعة
       'lively' فيديوهات الأدوات: رجعة صغيرة قبل الحركة، وزيادة واضحة، وضغطة على الوصول
       'punchy' الهوك والإعلانات: أقوى وأسرع
     المزاج من MV.mood('lively') في MV.ready، أو "motion": {"mood": "lively"} في theme.json.
       MV.go(t, at, dur)        → 0..1 (تحت الصفر في الرجعة، وفوق الواحد في الزيادة) — للمكان والحجم
       MV.curve('arrive', k)    → منحنى بالاسم: arrive · leave · glide · soft · snap · wobble
       MV.pop(t, at)            → {sx, sy}: يتمطّ وهو جاي، وينضغط لحظة الوصول، والحجم ثابت (sx×sy=1)
       MV.chain(i, n)           → تأخير البند i من n (تتابع)، والمجموع عمره ما يعدّي الميزانية (0.6 ث)
       MV.span(px)              → مدة حركة على قد مسافتها بالبكسل (الخروج أقصر من الدخول: {out:true})
       MV.bend(a, b, k, 0.15)   → نقطة على قوس بين [x,y] و[x,y] بدل الخط المستقيم */
  const MOODS = {
    deep:   { back: 0,   over: 0,    slow: 1.3, squish: 0 },
    clean:  { back: 0,   over: .035, slow: 1,   squish: .06 },
    lively: { back: .06, over: .09,  slow: .92, squish: .14 },
    punchy: { back: .09, over: .15,  slow: .8,  squish: .2 }
  };
  let moodPick = null;
  const moodKey = o => (o && o.mood) || moodPick || (THEME_RAW.motion && THEME_RAW.motion.mood) || 'clean';
  const moodOf = o => MOODS[moodKey(o)] || (warn(`المزاج «${moodKey(o)}» مش معروف — المتاح: ${Object.keys(MOODS).join('، ')}`), MOODS.clean);
  MV.mood = function (name) {
    if (name) { if (MOODS[name]) moodPick = name; else warn(`المزاج «${name}» مش معروف — المتاح: ${Object.keys(MOODS).join('، ')}`); }
    return moodKey();
  };
  const CURVES = {
    arrive: k => 1 - Math.pow(1 - k, 4),                               // يوصل بسرعة ويهدا
    leave:  k => k * k * k,                                            // يبدا هادي ويطلع بسرعة
    glide:  k => .5 - .5 * Math.cos(Math.PI * k),                      // حركة داخل الشاشة من مكان لمكان
    soft:   k => Math.sin(k * Math.PI / 2),                            // للشفافية والإضاءة
    snap:   k => (1 - Math.pow(2, -11 * k)) / (1 - Math.pow(2, -11)),  // وقفة حادّة (ستيكر، رقم)
    wobble: k => 1 - Math.exp(-5.5 * k) * Math.cos(8.5 * k)            // يرجف رجفتين ويستقر
  };
  MV.curve = function (name, k) {
    const f = CURVES[name] || (warn(`المنحنى «${name}» مش معروف — المتاح: ${Object.keys(CURVES).join('، ')}`), CURVES.arrive);
    k = clamp01(k); return k >= 1 ? 1 : f(k);
  };
  MV.go = function (t, at, dur, o = {}) {
    const m = moodOf(o), d = (dur || .4) * m.slow, u = (t - at) / d;
    if (u <= 0) return 0;
    if (u >= 1) return 1;
    const lead = m.back ? .24 : 0;                       // أول 24% من المدة: الرجعة، والحركة تنطلق قبل ما تخلص الرجعة بشوية
    const dip = lead ? m.back * Math.pow(Math.sin(Math.PI * Math.min(1, u / lead)), 2) : 0;
    const v = lead ? clamp01((u - lead * .75) / (1 - lead * .75)) : u;
    let k = 1 - Math.pow(1 - v, 4);
    if (m.over) k += m.over * Math.pow(Math.sin(Math.PI * clamp01((v - .5) * 2)), 2);   // زيادة في النص الثاني وترجع للواحد بنعومة
    return k - dip;
  };
  MV.pop = function (t, at, o = {}) {
    const m = moodOf(o), amt = o.amount != null ? o.amount : m.squish;
    if (!amt) return { sx: 1, sy: 1 };
    const pre = .09, post = .4 * m.slow;
    let f = 0;                                           // موجب = ينضغط (أعرض وأقصر) · سالب = يتمطّ
    if (t > at - pre && t < at) f = -.45 * Math.pow(Math.sin(Math.PI / 2 * (t - at + pre) / pre), 2);
    else if (t >= at && t < at + post) { const u = (t - at) / post; f = Math.exp(-4.5 * u) * Math.cos(Math.PI * 2.5 * u) * (1 - u); }
    const a = 1 - amt * f, b = 1 / a;
    return o.axis === 'x' ? { sx: a, sy: b } : { sx: b, sy: a };
  };
  MV.chain = function (i, n, o = {}) {
    if (n <= 1) return 0;
    const from = o.from || 'start';
    const rank = from === 'end' ? n - 1 - i : from === 'middle' ? Math.abs(i - (n - 1) / 2) : i;
    const top = from === 'middle' ? (n - 1) / 2 : n - 1;
    const step = Math.min(o.step != null ? o.step : .08, (o.budget != null ? o.budget : .6) / top);
    return rank * step;
  };
  MV.span = function (px, o = {}) {
    const m = moodOf(o);
    const d = Math.min(.9, .26 + .11 * Math.log2(1 + Math.abs(px || 0) / 120)) * m.slow;   // 0px≈0.26ث · عرض الشاشة≈0.61ث
    return o.out ? d * .75 : d;
  };
  MV.bend = function (a, b, k, amt = .15) {
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const cx = (a[0] + b[0]) / 2 - dy * amt, cy = (a[1] + b[1]) / 2 + dx * amt;     // نقطة تحكّم على العمود من النص
    const q = 1 - k;
    return [q * q * a[0] + 2 * q * k * cx + k * k * b[0], q * q * a[1] + 2 * q * k * cy + k * k * b[1]];
  };

  /* ── عمق الميدان (2.3) ───────────────────────────────────────
     زي عدسة الكاميرا: اللي عليه الفوكس حاد، والباقي يتغبّش على قد بعده عنه. ثلاث مستويات في الكادر:
       'back' الخلفية (السيارة والشباك) · 'person' الشخص (من القصّ) · 'front' الرسم القدّامي (كرت، اسم أداة)
     MV.focus(t, { start, end, keys: [[t1, 'person'], [t2, 'front'], [t3, 'all']], pull: .5, blur: 16, dim: .12 })
       ارسمها في طبقة 'video'، وشغّل masks للمدى كله. 'person' = الخلفية تتغبّش وهو حاد،
       'front' = الفوكس يمشي للرسم (الشخص يتغبّش شوية والخلفية أكثر)، 'all' = كل شي حاد.
       التنقّل بين المفاتيح ناعم (pull ثانية) ومعاه «تنفّس» خفيف للعدسة. الخلفية تتنظّف من ظل الشخص قبل الغباش.
     MV.frontBlur(t) → كم بكسل لازم يتغبّش الرسم القدّامي في اللحظة هذي (صفر لما الفوكس عليه)
     MV.soften(px, () => { …ارسم… }) يرسم أي حاجة مغبّشة — للكرت اللي يطلع من الفوكس. */
  const Z = { front: 0, person: .7, back: 1.7 };
  const FOC = { cv: {}, t: -1, state: null };
  function focusState(t, o) {
    const keys = (o.keys && o.keys.length ? o.keys : [[o.start || 0, 'person']]).slice().sort((a, b) => a[0] - b[0]);
    const pull = o.pull != null ? o.pull : .5;
    const at = k => k === 'all' ? { f: null, ap: 0 } : { f: Z[k] != null ? Z[k] : (warn(`focus: الهدف «${k}» مش معروف (person · front · back · all)`), Z.person), ap: 1 };
    let cur = at(keys[0][1]), moving = 0;
    for (let i = 1; i < keys.length; i++) {
      if (t < keys[i][0]) break;
      const nx = at(keys[i][1]), k = MV.curve('glide', (t - keys[i][0]) / pull);
      const f0 = cur.f != null ? cur.f : (nx.f != null ? nx.f : Z.person), f1 = nx.f != null ? nx.f : f0;
      cur = { f: f0 + (f1 - f0) * k, ap: cur.ap + (nx.ap - cur.ap) * k };
      if (k < 1) moving = Math.sin(Math.PI * k);
    }
    if (cur.f == null) cur.f = Z.person;
    const s0 = o.start != null ? o.start : keys[0][0], s1 = o.end != null ? o.end : 1e9;
    const env = MV.curve('soft', (t - s0) / .4) * (1 - MV.curve('soft', (t - s1) / .4));
    return { f: cur.f, ap: cur.ap * env, moving, env };
  }
  const blurOf = (st, z, B) => st.ap * B * Math.abs(z - st.f);
  function scratch(name, w, h) {
    const c = FOC.cv[name] || (FOC.cv[name] = document.createElement('canvas'));
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    const g = c.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'source-over'; g.filter = 'none'; g.clearRect(0, 0, w, h);
    return [c, g];
  }
  /* الخلفية بلا الشخص: نشيلوه من الفريم (القناع موسّع شوية)، ونعبّوا مكانه بألوان اللي حواليه من غباش واسع،
     فلما الخلفية تتغبّش ما يطلعش «شبح» الشخص حوالين القصّ */
  function cleanPlate(px) {
    const d = 4, w = W / d, h = H / d, [c, g] = scratch('plate', w, h);
    g.drawImage(VF, 0, 0, w, h);
    if (PRS_OK && PRS.naturalWidth) {
      g.globalCompositeOperation = 'destination-out';
      const r = 3;                                       // 3 بكسل في النسخة الصغيرة ≈ 12 في الكبيرة
      for (const [ox, oy] of [[0, 0], [r, 0], [-r, 0], [0, r], [0, -r], [r * .7, r * .7], [-r * .7, r * .7], [r * .7, -r * .7], [-r * .7, -r * .7]]) g.drawImage(PRS, ox, oy, w, h);
      g.globalCompositeOperation = 'destination-over';
      for (const rad of [5, 16, 48]) {                   // غباش يكبر خطوة خطوة، وكل بكسل ياخذ لون جيرانه الحقيقي (من غير ما يغمق)
        const [c2, g2] = scratch('fill', w, h); g2.filter = `blur(${rad}px)`; g2.drawImage(c, 0, 0); g2.filter = 'none';
        const im = g2.getImageData(0, 0, w, h), a = im.data;
        for (let i = 3; i < a.length; i += 4) a[i] = a[i] > 3 ? 255 : 0;
        g2.putImageData(im, 0, 0); g.drawImage(c2, 0, 0);
      }
      const [c3, g3] = scratch('avg', 1, 1); g3.drawImage(VF, 0, 0, 1, 1); g.drawImage(c3, 0, 0, w, h);
      g.globalCompositeOperation = 'source-over';
    }
    const m = Math.ceil(px / d * 2) + 2, [cb, gb] = scratch('plateBlur', w, h);   // نكبّروا شوية باش الأطراف ما تغمقش من الغباش
    gb.filter = `blur(${px / d}px)`; gb.drawImage(c, -m, -m, w + m * 2, h + m * 2);
    return cb;
  }
  function blurredPerson(px) {
    const d = px > 8 ? 4 : 2, w = W / d, h = H / d, [c, g] = scratch('person', w, h);
    g.filter = `blur(${px / d}px)`; g.drawImage(PRS, 0, 0, w, h);
    return c;
  }
  MV.focus = function (t, o = {}) {
    const st = focusState(t, o);
    FOC.t = t; FOC.state = st; FOC.B = o.blur || 16;
    if (st.ap <= .01 || !VF.naturalWidth) return st;
    const B = FOC.B, hasP = PRS_OK && PRS.naturalWidth;
    if (!hasP) warn('focus: ما فيش شخص مقصوص في الفريم هذا — شغّل masks للمدى كله (الفريم كامل بيتغبّش كخلفية)');
    const bBack = hasP ? blurOf(st, Z.back, B) : blurOf(st, Z.person, B), bPerson = blurOf(st, Z.person, B);
    const front = clamp01(1 - st.f / Z.person);          // قد ايش الفوكس ماشي للقدّام
    X.save();
    const breath = 1 + st.ap * (.004 * Math.sin(t * Math.PI * 2 / 4.6) + .012 * st.moving);
    X.translate(W / 2, H / 2); X.scale(breath, breath); X.translate(-W / 2, -H / 2);
    X.imageSmoothingEnabled = true; X.imageSmoothingQuality = 'high';
    if (bBack > .6) X.drawImage(cleanPlate(bBack), 0, 0, W, H); else X.drawImage(VF, 0, 0, W, H);
    const dim = (o.dim != null ? o.dim : .12) * front * st.env;
    if (dim > 0) { X.fillStyle = `rgba(4,6,10,${dim})`; X.fillRect(0, 0, W, H); }
    X.restore();
    if (hasP) {
      if (bPerson > .6) { X.save(); X.imageSmoothingQuality = 'high'; X.drawImage(blurredPerson(bPerson), 0, 0, W, H); X.restore(); }
      else MV.person();
    }
    return st;
  };
  MV.frontBlur = function (t) {
    if (!FOC.state || Math.abs(FOC.t - t) > 1e-6) return 0;
    return blurOf(FOC.state, Z.front, FOC.B) * .8;
  };
  MV.soften = function (px, fn) {
    X.save();
    if (px > .5) X.filter = `blur(${px.toFixed(1)}px)`;
    try { fn(); } finally { X.restore(); }
  };

  /* ── مزاج الصورة (2.8) ────────────────────────────────────────
     MV.look(t, 'memory', { start, end, amount: 1, only: 'all' | 'back' })   ← في طبقة 'video'، بعد باقي طبقات الفيديو
       يلوّن اللي انرسم لين الآن (الفيديو + لحظات العمق)، والكروت والكابشن فوقه يقعدوا بألوان اللوحة.
       'memory'  ذكرى: دفا، أسود مرفوع، تباين أهدى، حبيبات ناعمة، إطار يغمق من الأطراف — لقصة شخصية أو «زمان»
       'doc'     وثائقي: ألوان أهدى، توهّج خفيف حوالين الضو، حبيبات أنعم — لجملة فيها وزن أو معلومة ثقيلة
       'night'   ليل: بارد وغامق شوية، والراس يقعد واضح — لتأمل هادي
       only: 'back' = الخلفية بس تتلوّن وصلاح يقعد بلونه الطبيعي فوقها (يحتاج masks للمدى) — فصل عمق بلا ما نلمسوا وجهه.
       الدخول والخروج تدريجي (fade ثانية، افتراضي .35)، والحبيبات تتغيّر كل فريم بنفس الترتيب كل مرة (الرسم يتعاد زي ما هو). */
  const LOOKS = {
    memory: { css: 'sepia(.38) saturate(1.08) contrast(.86) brightness(1.05)', lift: [40, 28, 14, .55], tint: ['#ff9a3c', .14], grain: .09, vig: .4, glow: .1 },
    doc:    { css: 'saturate(.58) contrast(1.12) brightness(.95)', lift: [14, 18, 20, .45], tint: ['#d8c49a', .09], grain: .055, vig: .3, glow: .3 },
    night:  { css: 'saturate(.62) brightness(.76) contrast(1.08)', lift: [4, 12, 30, .55], tint: ['#4f7fd0', .17], grain: .05, vig: .5, glow: 0 }
  };
  const LK = { grain: null };
  function grainTile() {                     // بلاطة حبيبات 256² مولّدة مرة وحدة من مولّد أرقام ثابت البذرة
    if (LK.grain) return LK.grain;
    const n = 256, c = Object.assign(document.createElement('canvas'), { width: n, height: n }), g = c.getContext('2d');
    const im = g.createImageData(n, n); let s = 0x5a1a7;
    const rnd = () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 1000) / 1000; };
    for (let i = 0; i < im.data.length; i += 4) { const v = 128 + ((rnd() + rnd() + rnd()) / 3 - .5) * 190; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = 255; }
    g.putImageData(im, 0, 0); return (LK.grain = c);
  }
  MV.look = function (t, name, o = {}) {
    const L = LOOKS[name];
    if (!L) { warn(`look: «${name}» مش معروف (${Object.keys(LOOKS).join(' · ')})`); return 0; }
    const s0 = o.start != null ? o.start : 0, s1 = o.end != null ? o.end : 1e9, fd = o.fade != null ? o.fade : .35;
    const k = clamp01(o.amount != null ? o.amount : 1) * MV.curve('soft', (t - s0) / fd) * (1 - MV.curve('soft', (t - (s1 - fd)) / fd));
    if (k <= .005) return 0;
    const back = o.only === 'back';
    if (back && !(PRS_OK && PRS.naturalWidth)) warn('look: only:"back" يحتاج الشخص مقصوص — شغّل masks للمدى (الفريم كامل بيتلوّن)');
    const [src, gs] = scratch('lookSrc', W, H); gs.drawImage(cv, 0, 0);       // نسخة من اللي انرسم لين الآن
    const [fx, gf] = scratch('lookFx', W, H);
    gf.filter = L.css; gf.drawImage(src, 0, 0); gf.filter = 'none';
    if (L.glow) {                                                              // توهّج: الضو بس، مغبّش، فوق الصورة بـscreen
      const [hl, gh] = scratch('lookGlow', W / 4, H / 4);
      gh.filter = 'brightness(.75) contrast(3.2) blur(7px)'; gh.drawImage(src, 0, 0, W / 4, H / 4); gh.filter = 'none';
      gf.globalCompositeOperation = 'screen'; gf.globalAlpha = L.glow; gf.drawImage(hl, 0, 0, W, H); gf.globalAlpha = 1;
    }
    const [r, g, b, la] = L.lift;                                              // أسود مرفوع: الغامق ما يوصلش للصفر
    gf.globalCompositeOperation = 'lighten'; gf.fillStyle = `rgba(${r},${g},${b},${la})`; gf.fillRect(0, 0, W, H);
    gf.globalCompositeOperation = 'soft-light'; gf.fillStyle = rgba(L.tint[0], L.tint[1] * 4); gf.fillRect(0, 0, W, H);
    gf.globalCompositeOperation = 'overlay'; gf.globalAlpha = L.grain;
    const f = Math.round(t * (MV.fps || 30)), ox = (f * 97) % 256, oy = (f * 61) % 256;
    gf.fillStyle = gf.createPattern(grainTile(), 'repeat'); gf.translate(-ox, -oy); gf.fillRect(ox, oy, W, H); gf.setTransform(1, 0, 0, 1, 0, 0);
    gf.globalAlpha = 1; gf.globalCompositeOperation = 'source-over';
    if (L.vig) {
      const v = gf.createRadialGradient(W / 2, H * .42, H * .28, W / 2, H * .45, H * .78);
      v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, `rgba(0,0,0,${L.vig})`); gf.fillStyle = v; gf.fillRect(0, 0, W, H);
    }
    X.save(); X.setTransform(1, 0, 0, 1, 0, 0); X.globalAlpha = k; X.drawImage(fx, 0, 0); X.restore();
    if (back) MV.person();
    return k;
  };

  /* ── مطابقة اللقطات المدخّلة (2.8) ────────────────────────────
     bash run.sh match <صورة|مقطع…> يقيس كل لقطة مقابل تصوير صلاح ويكتب match.json.
     MV.fit('shot.png') → فلتر جاهز ('brightness(..) contrast(..) saturate(..)') يقرّب اللقطة لإضاءة الفيديو، أو 'none'.
       X.save(); X.filter = MV.fit('shot.png'); X.drawImage(MV.image('shot.png'), …); X.restore(); */
  let MATCH = {};
  MV.fit = function (src) {
    const base = String(src || '').split('/').pop(), m = MATCH[src] || MATCH[base];
    return m && m.filter ? m.filter : 'none';
  };

  /* ── التهيئة ─────────────────────────────────────────────── */
  window.init = async function (data) {
    data = data || {};
    caps = data.caps || caps;
    /* المسافة غير المنكسرة للربط فقط — نشيلها من أطراف الكلمة قبل القياس والرسم */
    const trimNb = s => String(s).replace(/^[\u00a0\s]+|[\u00a0\s]+$/g, '');
    caps.cards = (caps.cards || []).map(c => Object.assign({}, c, { w: (c.w || []).map(w => Object.assign({}, w, { t: trimNb(w.t) })) }));
    const th = Object.assign({}, data.theme || {});
    window.THEME_RAW = th;
    window.ACC = th.acc || th.mustard || '#FF5C8A';
    window.INK = th.ink || th.tealDeep || '#1D1B22';
    window.BG = th.bg || th.cream || '#FFFFFF';
    window.CLAY = th.clay || th.teal || INK;
    window.MUT = th.mut || '#6F8790';
    window.ON_ACC = th.onAcc || (luminance(ACC) > .45 ? INK : '#FFFFFF');
    MV.cards = caps.cards; MV.total = data.total || caps.total || 0; MV.fps = data.fps || 30; MV.theme = th;
    VOICE = data.voice && Array.isArray(data.voice.v) ? data.voice : null;
    MATCH = (data.match && data.match.assets) || {};
    if (!window.SCENES) window.SCENES = [{ s: 0, e: 1e9, m: R_FULL }];

    const fam = th.font || 'Tajawal';
    const sample = 'الذكاء الاصطناعي AI 123';
    const loads = [400, 500, 700, 800, 900].map(w => document.fonts.load(`${w} 60px ${fam}`, sample))
      .concat([400, 700, 800, 900].map(w => document.fonts.load(`${w} 60px Inter`, 'AI 123')));
    await Promise.all(loads.map(p => p.catch(() => null)));
    if (!document.fonts.check(`700 60px ${fam}`, 'عربي')) warn(`الخط ${fam} ما تحمّلش — تأكد من ملفات الخطوط في مجلد الشغل`);

    started = true;
    for (const fn of readyFns.splice(0)) { try { fn(); } catch (e) { warn('ready: ' + e.message); } }
    await imagesReady();
    return true;
  };

  /* ── تحميل الصور لكل فريم ───────────────────────────────── */
  function load(img, src) {
    return new Promise(res => {
      if (!src) return res(false);
      if (img.getAttribute('src') === src && img.complete && img.naturalWidth) return res(true);
      img.onload = () => res(true); img.onerror = () => res(false); img.src = src;
    });
  }

  /* ── الكابشن ─────────────────────────────────────────────────
     capStyle 'card'   (مهارة صلاح): كرت فاتح في الثلث السفلي، الكلمة اللي تنطق بلون التمييز، المميزة بخلفية ملوّنة.
     capStyle 'shadow' (أسلوب صلاح): نص أبيض عريض بإطار غامق وظل فوق الراس، المميزة تتلوّن لحظة نطقها.
     capBottom = الحافة السفلية للكابشن. الجملة اللي ما تساعش سطر = صفحات متوازنة بالتتابع (سطر واحد دايمًا). */
  const STYLES = {
    /* size/min: سطر واحد يصغر لين min · لو ما ساعش: صفحات بخط pageSize (يصغر لين pageMin) */
    card:   { size: 66, min: 54, pageSize: 60, pageMin: 46, maxW: 930, wN: 700, wH: 800, padX: 42, padY: 24, gap: .30, hotPad: .36 },
    shadow: { size: 84, min: 60, pageSize: 66, pageMin: 52, maxW: 940, wN: 900, wH: 900, padX: 0, padY: 10, gap: .34, hotPad: 0 }
  };
  const capStyle = () => (THEME_RAW.capStyle === 'card' || !THEME_RAW.capStyle) ? 'card' : 'shadow';

  function wordFont(word, size, weight) {
    const latinOnly = LATIN.test(word) && !ARABIC.test(word);
    return { font: `${weight} ${latinOnly ? Math.round(size * .9) : size}px ${latinOnly ? 'Inter' : (THEME_RAW.font || 'Tajawal')}`, dir: latinOnly ? 'ltr' : 'rtl' };
  }

  function layoutCard(card) {
    if (card._lay) return card._lay;
    const S = STYLES[capStyle()];
    const measure = sz => card.w.map(w => {
      const f = wordFont(w.t, sz, w.hot ? S.wH : S.wN); X.font = f.font;
      return { w: X.measureText(w.t).width + (w.hot ? sz * S.hotPad : 0), f };
    });
    const span = (ms, sz, ids) => ids.reduce((a, i) => a + ms[i].w, 0) + (ids.length - 1) * sz * S.gap;
    const all = card.w.map((_, i) => i);
    let size = S.size, m = measure(size), pages;
    while (span(m, size, all) > S.maxW && size > S.min) { size -= 2; m = measure(size); }
    if (span(m, size, all) <= S.maxW) pages = [all];
    else {
      /* صفحات متوازنة: أقل عدد صفحات، والكلمات موزّعة بالعرض */
      size = S.pageSize; m = measure(size);
      for (let k = 2; k <= all.length; k++) {
        const target = span(m, size, all) / k; pages = [[]]; let acc = 0;
        all.forEach(i => { const cur = pages[pages.length - 1]; const add = m[i].w + (cur.length ? size * S.gap : 0);
          if (cur.length && acc + add / 2 > target && pages.length < k) { pages.push([i]); acc = m[i].w; } else { cur.push(i); acc += add; } });
        let sz = size, mm = m;
        while (pages.some(p => span(mm, sz, p) > S.maxW) && sz > S.pageMin) { sz -= 2; mm = measure(sz); }
        if (!pages.some(p => span(mm, sz, p) > S.maxW)) { size = sz; m = mm; break; }
      }
    }
    const widths = pages.map(p => span(m, size, p));
    const starts = pages.map((p, k) => k === 0 ? card.s : card.w[p[0]].s - .02);
    card._lay = { size, m, pages, widths, starts, S };
    return card._lay;
  }

  function drawCaption(t) {
    const style = capStyle();
    /* الكروت المتلاصقة (فاصل أقل من BRIDGE) تتبدّل بدون رمشة: الكرت يقعد لين يبدأ اللي بعده */
    const BRIDGE = .2, cs = caps.cards;
    const i = cs.findIndex((c, k) => t >= c.s && t < (cs[k + 1] && cs[k + 1].s - c.e < BRIDGE ? cs[k + 1].s : c.e));
    if (i < 0) return;
    const card = cs[i]; if (card.nocap || !card.w.length) return;
    const L = layoutCard(card), S = L.S;
    let pg = 0; L.starts.forEach((s0, k) => { if (t >= s0) pg = k; });
    const ids = L.pages[pg], pw = L.widths[pg], pStart = L.starts[pg];
    const lastPage = pg === L.pages.length - 1;
    const prev = cs[i - 1], next = cs[i + 1];
    const joinIn = pg > 0 || (prev && !prev.nocap && card.s - prev.e < BRIDGE);
    const joinOut = !lastPage || (next && !next.nocap && next.s - card.e < BRIDGE);
    const kin = joinIn ? 1 : outCubic(prog(t, pStart, pStart + .18));
    const kout = joinOut ? 0 : prog(t, card.e - .12, card.e);
    const a = kin * (1 - kout);
    if (a <= 0) return;

    const bottom = THEME_RAW.capBottom || (style === 'card' ? 1460 : 668);
    const lineH = L.size * (style === 'card' ? 1.42 : 1.3);
    const boxW = pw + S.padX * 2, boxH = lineH + S.padY * 2;
    const cx = W / 2, cy = bottom - boxH / 2 + (1 - kin) * (style === 'card' ? 22 : 14);
    const sc = style === 'card'
      ? (joinIn ? .985 : .955) + (joinIn ? .015 : .045) * outBack(Math.min(1, prog(t, pStart, pStart + (joinIn ? .14 : .22))))
      : (joinIn ? 1 : .97 + .03 * outCubic(prog(t, pStart, pStart + .18)));

    X.save(); X.globalAlpha = a; X.translate(cx, cy); X.scale(sc, sc); X.translate(-cx, -cy);
    if (style === 'card') {
      const bx = cx - boxW / 2, by = cy - boxH / 2;
      X.shadowColor = 'rgba(0,0,0,.28)'; X.shadowBlur = 34; X.shadowOffsetY = 12;
      X.fillStyle = rgba(THEME_RAW.cream || BG, .97); rr(bx, by, boxW, boxH, 18); X.fill();
      X.shadowColor = 'transparent';
      X.fillStyle = ACC; rr(bx + boxW - 13, by + 14, 8, boxH - 28, 4); X.fill();
    }

    /* مواقع الكلمات من اليمين لليسار */
    const y = cy + L.size * (style === 'card' ? .05 : .04);
    let x = cx + pw / 2; const pos = [];
    ids.forEach((wi, k) => { const mw = L.m[wi]; pos.push(x - mw.w / 2); x -= mw.w + (k < ids.length - 1 ? L.size * S.gap : 0); });
    const put = (wi, wx, fn) => { const mw = L.m[wi]; X.font = mw.f.font; X.direction = mw.f.dir; X.textAlign = 'center'; X.textBaseline = 'middle'; fn(card.w[wi].t, wx, mw); };
    const popScale = word => word.hot && t >= word.s ? 1 + .12 * (1 - outCubic(prog(t, word.s, word.s + .22))) : 1;

    if (style === 'card') {
      const ink = THEME_RAW.ink || INK;
      ids.forEach((wi, k) => {
        const word = card.w[wi], mw = L.m[wi], wx = pos[k];
        const said = t >= word.s, now = said && t < word.e;
        if (word.hot && said) {
          const kh = outBack(prog(t, word.s, word.s + .16));
          const hw = mw.w * (.6 + .4 * kh), hh = L.size * 1.18 * (.7 + .3 * kh);
          X.save(); X.globalAlpha *= clamp01(kh * 1.5); X.fillStyle = ACC;
          X.translate(wx, y - L.size * .05); X.rotate(-.02); rr(-hw / 2, -hh / 2, hw, hh, L.size * .22); X.fill(); X.restore();
        }
        put(wi, wx, (s) => {
          X.globalAlpha = a * (said ? 1 : .62);
          X.fillStyle = word.hot && said ? ON_ACC : now ? ACC : ink;
          const k2 = now && !word.hot ? 1 + .06 * (1 - prog(t, word.s, word.s + .2)) : 1;
          X.save(); X.translate(wx, y); X.scale(k2, k2); X.fillText(s, 0, 0); X.restore();
        });
      });
    } else {
      const edge = rgba(THEME_RAW.tealDeep || INK, .94);
      /* المرور الأول: الإطار والظل · الثاني: التعبئة — باش إطار كلمة ما يغطيش كلمة جنبها */
      ids.forEach((wi, k) => { const word = card.w[wi]; put(wi, pos[k], (s) => {
        const k2 = popScale(word); X.save(); X.translate(pos[k], y); X.scale(k2, k2);
        X.shadowColor = 'rgba(0,0,0,.55)'; X.shadowBlur = L.size * .28; X.shadowOffsetY = L.size * .08;
        X.lineJoin = 'round'; X.lineWidth = L.size * .17; X.strokeStyle = edge; X.strokeText(s, 0, 0); X.restore(); }); });
      ids.forEach((wi, k) => { const word = card.w[wi]; put(wi, pos[k], (s) => {
        const k2 = popScale(word); X.save(); X.translate(pos[k], y); X.scale(k2, k2);
        X.fillStyle = word.hot && t >= word.s ? ACC : '#FFFFFF'; X.fillText(s, 0, 0); X.restore(); }); });
    }
    X.restore();
  }

  /* ── رسم فريم واحد ───────────────────────────────────────── */
  function runLayer(list, t) {
    for (const l of list) {
      X.save();
      try { l.fn(t); } catch (e) { warn(`طبقة ${l.name}: ${e.message}`); }
      X.restore();
    }
  }

  window.drawFrame = async function (t, vfSrc, prsSrc) {
    MV.t = t;
    await imagesReady();
    await load(VF, vfSrc);
    window.PRS_OK = prsSrc ? await load(PRS, prsSrc) : false;
    X.setTransform(1, 0, 0, 1, 0, 0); X.globalAlpha = 1; X.globalCompositeOperation = 'source-over';
    X.fillStyle = '#000'; X.fillRect(0, 0, W, H);
    let scene = null;
    for (const s of SCENES) if (t >= s.s && t < s.e) scene = s;   // آخر مشهد مطابق يغلب
    X.save();
    try { (scene && typeof scene.m === 'function' ? scene.m : R_FULL)(t, scene); } catch (e) { warn('مشهد: ' + e.message); R_FULL(); }
    X.restore();
    runLayer(layers.video, t);
    runLayer(layers.overlay, t);
    if (!(scene && scene.nocap)) { X.save(); try { drawCaption(t); } catch (e) { warn('كابشن: ' + e.message); } X.restore(); }
    runLayer(layers.top, t);
    return true;
  };

  window.grabFrame = function (q) { return cv.toDataURL('image/jpeg', q || .93); };
  window.engineWarnings = () => Array.from(warned);
})();
