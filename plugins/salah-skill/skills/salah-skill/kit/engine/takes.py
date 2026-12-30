# مهارة صلاح — الجملة المعادة + السكتات الطويلة: python3 takes.py <work> [أمر]
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
# كُتب من الصفر لمحرّك صلاح (Salah Engine).
#
# السكتات: نفس قاعدة «قص الممنتج» (tools/cut.py): السكوت = أهدى من ذروة الكلام بـ26dB، والقص في نصه بس
# (يقعد طرف من السكتة على كل جهة)، فعمره ما يقص نص كلمة. بعد القص الوصلات تتفرّغ من جديد للتأكد.
#
# الفكرة: لما المتكلم يغلط ويعاود الجملة، المحاولة الأخيرة هي الصح. نقسّم الصوت الأصلي لـ«مقاطع»
# (كلام بين سكتتين واضحتين)، نفرّغ كل مقطع لحاله، ونقارن كل مقطع بالمقاطع اللي بعده: لو بداية مقطع
# لاحق تعاود نفس كلام مقطع قبله، الأول محاولة فاشلة وينشال. القص في أهدى نقطة بالسكتة.
#
# الأوامر (bash run.sh takes …):
#   (بلا أمر)      ← يحلل أول مرة، يشيل المحاولات الأكيدة، ويطبع اللي انشال واللي مش متأكد منه
#   list            ← كل المقاطع مرقّمة: ✂️ منشال · 🤔 يشبه إعادة (باقي) · بلا علامة = باقي
#   cut 4 7         ← شيل مقاطع بأرقامها (إعادة فاتت التحليل، أو 🤔 تأكدت منها من المعنى)
#   back 4          ← رجّع مقطع انشال
#   breath [ث|off|on] ← قص السكتات (شغّال دايمًا — قاعدة صلاح «قص زي الممنتج»): أي سكوت أطول من 0.25ث
#                       يقعد منه 0.15ث بس. breath 0.2 = يقعد 0.2 · off = السكتات كما هي · on = يرجع الافتراضي
#   off             ← الفيديو الأصلي كامل (يلغي كل القص)
#   stamp           ← داخلي: بعد إعادة init يكتب خريطة القص في cut.json، ونوافذ الوصلات في takes_joins.txt
#
# كل شي يتحسب دايمًا من الملف الأصلي (orig/)، فأي أمر ينعاد أو يتلغى بلا خسارة.
import sys, os, re, json, subprocess, difflib
import numpy as np

work = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
cmd = sys.argv[2] if len(sys.argv) > 2 else 'auto'
args = sys.argv[3:]
OD = os.path.join(work, 'orig'); os.makedirs(OD, exist_ok=True)
STATE = os.path.join(work, 'takes.json')
HOME = os.path.expanduser(os.environ.get('SALAH_HOME', '~'))
SR = 16000

def sh(*c):
    r = subprocess.run(list(c), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode: raise SystemExit('❌ ' + ' '.join(c[:3]) + ' …\n' + r.stderr[-600:])
    return r.stdout
def jload(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def jsave(p, o): json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
def fmt(t): return f'{int(t // 60)}:{t % 60:05.2f}'

# ── 1) المصدر الأصلي: يتسجّل مرة وحدة، وكل الحسابات منه ─────────────────────────
src_txt = os.path.join(OD, 'source.txt')
if not os.path.isfile(src_txt):
    cur = os.path.realpath(os.path.join(work, 'src.mp4'))
    if not os.path.isfile(cur): raise SystemExit('❌ ما فيش src.mp4 — شغّل bash run.sh init <الفيديو> أول')
    if os.path.basename(cur) == 'src_takes.mp4': raise SystemExit('❌ src.mp4 مقصوص من قبل وما فيش orig/source.txt — عاود init على الفيديو الأصلي')
    open(src_txt, 'w').write(cur)
SRC = open(src_txt).read().strip()
if not os.path.isfile(SRC): raise SystemExit(f'❌ الفيديو الأصلي مش موجود: {SRC}')
OWAV = os.path.join(OD, 'audio16k.wav')
if not os.path.isfile(OWAV):
    sh('ffmpeg', '-v', 'error', '-i', SRC, '-ac', '1', '-ar', str(SR), '-y', OWAV)
SRC_DUR = float(sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', SRC).strip())

import soundfile as sf
wav, _ = sf.read(OWAV, dtype='float32')
if wav.ndim > 1: wav = wav.mean(1)

# طاقة الصوت كل 10ms (للقص في أهدى نقطة، ولفحص السكتات)
STEP = SR // 100
nfr = len(wav) // STEP
energy = 10 * np.log10((wav[:nfr * STEP].reshape(nfr, STEP).astype(np.float64) ** 2).mean(1) + 1e-10)
quiet_floor = float(np.percentile(energy, 8))
def quietest(a, b):
    """أهدى 10ms بين a و b (ثواني) — نقطة القص."""
    i, j = max(0, int(a * 100)), min(nfr, int(b * 100))
    if j - i < 2: return (a + b) / 2
    seg = np.convolve(energy[i:j], np.ones(3) / 3, mode='same')
    calm = np.flatnonzero(seg <= seg.min() + 1.5)               # كل النقاط الهادية تقريبًا بنفس القدر…
    mid = (j - i) / 2
    return (i + int(calm[np.argmin(np.abs(calm - mid))]) + .5) / 100   # …ناخذ أقربها لنص السكتة

# ── 2) المقاطع + تفريغ كل مقطع لحاله (مرة وحدة، ينحفظ) ────────────────────────────
PH = os.path.join(OD, 'phrases.json')
def build_phrases():
    import sherpa_onnx
    M = HOME + '/models/'
    vc = sherpa_onnx.VadModelConfig()
    vc.silero_vad.model = M + 'silero_vad.onnx'
    vc.silero_vad.threshold = .45
    vc.silero_vad.min_silence_duration = .12
    vc.silero_vad.min_speech_duration = .08
    vc.silero_vad.max_speech_duration = 25
    vc.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(vc, buffer_size_in_seconds=max(60, int(len(wav) / SR) + 30))
    speech, w = [], vc.silero_vad.window_size
    def take():
        while not vad.empty():
            s = vad.front; speech.append([s.start / SR, (s.start + len(s.samples)) / SR]); vad.pop()
    for k in range(0, len(wav), w): vad.accept_waveform(wav[k:k + w]); take()
    vad.flush(); take()
    # مقطع = كلام متصل؛ سكتة 0.38ث أو أكثر تفصل (اللي يعاود جملة يوقف قبلها عادةً)
    groups = []
    for s in speech:
        if groups and s[0] - groups[-1][-1][1] < .38 and s[1] - groups[-1][0][0] < 14: groups[-1].append(s)
        else: groups.append([s])
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=M + 'sherpa-onnx-whisper-turbo/turbo-encoder.int8.onnx',
        decoder=M + 'sherpa-onnx-whisper-turbo/turbo-decoder.int8.onnx',
        tokens=M + 'sherpa-onnx-whisper-turbo/turbo-tokens.txt',
        language='ar', task='transcribe', num_threads=2, tail_paddings=6000)
    out = []
    for g in groups:
        a, b = g[0][0], g[-1][1]
        st = rec.create_stream()
        if hasattr(st, 'set_option'): st.set_option('max_tokens_per_second', '20')   # الليبي يحتاج رموز أكثر: بلا هذا نسخ sherpa-onnx الجديدة تقص آخر الجملة
        st.accept_waveform(SR, wav[max(0, int((a - .15) * SR)):min(len(wav), int((b + .2) * SR))])
        rec.decode_stream(st)
        try: txt = st.result.text.strip()
        except Exception: txt = ''
        out.append({'s': round(a, 3), 'e': round(b, 3), 'speech': [[round(x, 3), round(y, 3)] for x, y in g], 'text': txt})
        print(f'  {len(out):3d}  {fmt(a)}  {txt}', flush=True)
    jsave(PH, {'src': SRC, 'phrases': out, 'speech': speech})
    return out

# ── 3) مقارنة النص العربي ────────────────────────────────────────────────────────
HARAKAT = re.compile('[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]')
def norm(s):
    s = HARAKAT.sub('', s or '')
    s = re.sub('[إأآٱ]', 'ا', s).replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي')
    s = re.sub(r'[^\w\s]', ' ', s.lower())
    return ' '.join(s.split())
NUMW = ('واحد', 'وحده', 'اثنين', 'زوز', 'ثلاث', 'اربع', 'خمس', 'ست', 'سته', 'سبع', 'ثمان', 'تسع', 'عشر', 'عشره', 'عشرين',
        'ثلاثين', 'اربعين', 'خمسين', 'ميه', 'مية', 'ميت', 'الف', 'الاف', 'مليون', 'نص', 'ربع')
def bare(w): return w[1:] if len(w) > 3 and w[0] in 'وف' else w
def nums(ws): return {w for w in ws if any(ch.isdigit() for ch in w) or bare(w) in NUMW}
def ratio(a, b): return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()

def misses(wa, wb):
    """مواقع كلمات الأول اللي ما تتطابقش مع نفس الموقع في اللاحق (تسامح بسيط مع غلط التفريغ)."""
    return [k for k in range(len(wa)) if k >= len(wb) or ratio(wa[k], wb[k]) < .75]

def judge(P):
    """لكل مقطع: هل هو محاولة أولى لمقطع بعده؟ يرجّع (أكيد، مش متأكد) — قوائم {i, j, score, why}.
    أكيد = الأول بداية اللاحق كلمة بكلمة (تسامح بكلمة وحدة)، أو نفس الكلام بزيادة في النص.
    التشابه بالحروف بس (جمل متوازية: «الأداة الأولى…/الأداة الثانية…») = مش متأكد، يبقى."""
    sure, maybe = [], []
    T = [norm(p['text']) for p in P]
    for i, a in enumerate(T):
        wa = a.split()
        if len(a) < 4 or not wa: continue
        best = None
        for j in range(i + 1, min(len(P), i + 4)):
            b = T[j]; wb = b.split()
            if not wb or P[j]['s'] - P[i]['e'] > 20: break
            h = ratio(a, b[:int(len(a) * 1.2) + 2])                 # بداية اللاحق بطول الأول تقريبًا
            ms = misses(wa, wb)                                         # كلمة وحدة غلط مسموحة: آخر كلمة (انقطعت)، أو أي كلمة في جملة طويلة
            exact = len(wa) >= 2 and 0 not in ms and (not ms or (len(ms) == 1 and (len(wa) >= 4 or ms[0] == len(wa) - 1)))
            sa, sb = {bare(w) for w in wa}, {bare(w) for w in wb}
            reword = len(wa) >= 3 and wa[0] == wb[0] and not (sa - sb)  # نفس الكلام بزيادة في النص («قدرنا نحل المشكلة» ← «قدرنا نعرف السبب ونحل المشكلة»)
            swap = exact and len(ms) == 1 and ms[0] < len(wa) - 1 and len(wb) <= len(wa)   # كلمة وسط تبدلت وما زادش شي
            score = max(h, .9 if exact else 0, .82 if reword else 0)
            if best is None or score > best['score']:
                best = {'i': i, 'j': j, 'score': round(score, 3), 'exact': exact and not swap, 'reword': reword, 'swap': swap}
        if not best or best['score'] < .62: continue
        i, j = best['i'], best['j']; wb = T[j].split()
        if nums(wa) != nums(wb[:len(wa) + 2]):
            best['why'] = 'الأرقام مختلفة — ممكن جملتين قصد'; maybe.append(best)
        elif len(wa) <= 3 and T[i] == T[j] and P[j]['s'] - P[i]['e'] < .7:
            best['why'] = 'كلمة قصيرة متكررة ورا بعض — ممكن تأكيد مقصود'; maybe.append(best)
        elif best['swap']:
            best['why'] = 'كلمة وحدة تبدلت — تصحيح ولا جملتين متوازيتين؟'; maybe.append(best)
        elif j == i + 1 and (best['exact'] or best['reword']):
            best['why'] = 'عاودها مباشرة'; sure.append(best)
        elif j > i + 1 and (best['exact'] or best['reword']):
            best['why'] = f'تتعاود بعد {j - i - 1} مقطع — اللي بينهم ممكن من نفس المحاولة'; maybe.append(best)
        else:
            best['why'] = 'تشبه بالحروف بس — ممكن جمل متوازية'; maybe.append(best)
    return sure, maybe

# ── 4) خريطة القص ────────────────────────────────────────────────────────────────
MINP = 0.25                                                            # أقصر سكتة تتقصّ (قاعدة صلاح)
def plan(P, removed, breath):
    """يرجّع مقاطع الإبقاء [[من،إلى],…] بزمن الأصل."""
    cuts = []
    bnd = [0.0] + [quietest(P[k - 1]['e'], P[k]['s']) for k in range(1, len(P))] + [SRC_DUR]
    for k in sorted(removed):
        if 0 <= k < len(P):
            a = bnd[k] if k else max(0.0, P[0]['s'] - .02)
            cuts.append([a, bnd[k + 1] if k + 1 < len(P) else SRC_DUR])
    if breath:                                                        # قص السكتات: كل سكوت ≥ MINP يقعد منه breath بس، نصّه على كل جهة
        side = float(breath) / 2
        q = energy < float(np.percentile(energy, 90)) - 26
        i = 0
        while i < nfr:
            if not q[i]: i += 1; continue
            j = i
            while j < nfr and q[j]: j += 1
            if (j - i) / 100 >= MINP:
                a, b = i / 100 + side, j / 100 - side
                if i == 0: a = 0.0                                        # البداية: الهوك يبدأ فورًا
                if j >= nfr: b = SRC_DUR                                  # النهاية
                if b - a > .02: cuts.append([a, b])
            i = j
    joined = []                                                       # مناطق القص المتلاصقة تصير منطقة وحدة
    for a, b in sorted(cuts):
        if not joined or a > joined[-1][1] + .03: joined.append([a, b])
        elif b > joined[-1][1]: joined[-1][1] = b
    keep, t = [], 0.0
    for a, b in joined:
        if a - t > .06: keep.append([round(t, 3), round(a, 3)])
        t = max(t, b)
    if SRC_DUR - t > .06: keep.append([round(t, 3), round(SRC_DUR, 3)])
    return keep

def render(keep, out):
    """يقص الفيديو الأصلي على مقاطع الإبقاء. تلاشي صوت 6ms على كل وصلة باش ما فيش طقة."""
    pv = sh('ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
            'stream=pix_fmt,color_space,color_transfer,color_primaries', '-of', 'default=nw=1', SRC)
    v = dict(l.split('=', 1) for l in pv.splitlines() if '=' in l)
    has_a = bool(sh('ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=index', '-of', 'csv=p=0', SRC).strip())
    parts, f = [], []
    for k, (a, b) in enumerate(keep):
        f.append(f'[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{k}]')
        if has_a:
            d = b - a
            f.append(f'[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,afade=t=in:d=0.006,afade=t=out:st={max(0, d - .006):.3f}:d=0.006[a{k}]')
        parts.append(f'[v{k}]' + (f'[a{k}]' if has_a else ''))
    f.append(''.join(parts) + f'concat=n={len(keep)}:v=1:a={1 if has_a else 0}[vo]' + ('[ao]' if has_a else ''))
    fc = os.path.join(OD, 'cut.fc'); open(fc, 'w').write(';\n'.join(f))
    pix = v.get('pix_fmt', 'yuv420p'); pix = pix if pix in ('yuv420p', 'yuv420p10le') else 'yuv420p'
    tags = []
    for key, opt in (('color_primaries', '-color_primaries'), ('color_transfer', '-color_trc'), ('color_space', '-colorspace')):
        if v.get(key) and v[key] not in ('unknown', 'reserved'): tags += [opt, v[key]]
    c = ['ffmpeg', '-v', 'error', '-i', SRC, '-filter_complex_script', fc, '-map', '[vo]']
    if has_a: c += ['-map', '[ao]', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000']
    c += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', pix] + tags + ['-movflags', '+faststart', '-y', out]
    sh(*c)

# ── 5) الأوامر ───────────────────────────────────────────────────────────────────
KEEP = 0.15                                                            # كم يقعد من كل سكتة
st = jload(STATE, {'auto': [], 'cut': [], 'back': [], 'maybe': [], 'breath': KEEP, 'keep': None})
ph = jload(PH)
if cmd == 'stamp':
    cj = jload(os.path.join(work, 'cut.json'), {})
    jf = os.path.join(work, 'takes_joins.txt')
    if os.path.isfile(jf): os.remove(jf)
    if st.get('keep'):
        K = st['keep']
        cj.update({'keep': K, 'src_dur': round(SRC_DUR, 3), 'source': SRC, 'takes': True})
        jsave(os.path.join(work, 'cut.json'), cj)
        # الوصلات بزمن الفيديو الجديد: وصلات الإعادات أول (هذي اللي ممكن تاكل كلمة)، وبعدها أطول السكتات
        new = lambda t: sum(min(e, t) - s0 for s0, e in K if s0 < t)
        cuts = [(K[k][1], K[k + 1][0]) for k in range(len(K) - 1)]
        rt = set(round(x, 2) for x in st.get('retake_at', []))
        cuts.sort(key=lambda c: (not any(c[0] - .05 <= x <= c[1] + .05 for x in rt), -(c[1] - c[0])))
        dur = sum(e - s0 for s0, e in K)
        win = [f'{max(0, new(a) - 1.6):.2f}-{min(dur, new(a) + 1.6):.2f}' for a, _ in cuts[:12]]
        if win: open(jf, 'w').write(' '.join(win))
    sys.exit(0)

if not ph or ph.get('src') != SRC:
    print('🎧 نقسّم الصوت لمقاطع ونفرّغ كل مقطع لحاله …')
    P = build_phrases()
else:
    P = ph['phrases']
if not P: raise SystemExit('❌ ما لقيتش كلام في الفيديو')

if cmd == 'auto' or not os.path.isfile(STATE):
    sure, maybe = judge(P)
    st['auto'] = [x['i'] for x in sure]; st['maybe'] = maybe; st['sure'] = sure
if cmd == 'cut':   st['cut'] = sorted(set(st['cut']) | {int(x) - 1 for x in args}); st['back'] = [b for b in st['back'] if b + 1 not in map(int, args)]
if cmd == 'back':  st['back'] = sorted(set(st['back']) | {int(x) - 1 for x in args}); st['cut'] = [c for c in st['cut'] if c + 1 not in map(int, args)]
if cmd == 'breath': st['breath'] = None if (args and args[0] == 'off') else KEEP if (not args or args[0] == 'on') else float(args[0])
if cmd == 'off':   st.update({'auto': [], 'cut': [], 'back': [], 'breath': None})

removed = (set(st['auto']) | set(st['cut'])) - set(st['back'])
maybe_i = {m['i']: m for m in st.get('maybe', [])}
why = {x['i']: x for x in st.get('sure', [])}

def show():
    for k, p in enumerate(P):
        mark = '✂️' if k in removed else ('🤔' if k in maybe_i else '  ')
        print(f"{mark} {k + 1:3d}  {fmt(p['s'])}–{fmt(p['e'])}  {p['text']}")
if cmd == 'list':
    show(); sys.exit(0)

keep = plan(P, removed, st['breath'])
bnd_at = lambda k: quietest(P[k - 1]['e'], P[k]['s']) if k else P[0]['s']
st['retake_at'] = [bnd_at(k) for k in sorted(removed) if 0 <= k < len(P)]
full = len(keep) == 1 and keep[0][0] < .07 and keep[0][1] > SRC_DUR - .07
new_dur = sum(b - a for a, b in keep)
same = st.get('keep') == keep and os.path.isfile(os.path.join(work, 'src_takes.mp4'))
st['keep'] = None if full else keep
jsave(STATE, st)

todo = os.path.join(work, 'takes.todo')
cur = os.path.realpath(os.path.join(work, 'src.mp4'))
if full:
    if cur != SRC: open(todo, 'w').write(SRC)
elif not same or os.path.basename(cur) != 'src_takes.mp4':
    print('🎬 نقص الفيديو …', flush=True)
    render(keep, os.path.join(work, 'src_takes.mp4'))
    open(todo, 'w').write(os.path.join(work, 'src_takes.mp4'))

# ── التقرير ──
gone = sorted(removed)
if gone:
    print(f'✂️ شلت {len(gone)} مقطع كان عايده (تبقى المحاولة الأخيرة):')
    for k in gone:
        x = why.get(k); tag = f" ← عاوده في {x['j'] + 1}" if x else ' ← بطلبك'
        print(f"   {k + 1:3d}  {fmt(P[k]['s'])}  «{P[k]['text']}»{tag}")
else:
    print('✅ ما فيش جمل معادة أكيدة')
left = [m for m in st.get('maybe', []) if m['i'] not in removed]
if left:
    print('🤔 تشبه إعادة وخليتها — احكم من المعنى (cut <رقم> لو إعادة):')
    for m in left:
        print(f"   {m['i'] + 1:3d} ↔ {m['j'] + 1:<3d} «{P[m['i']]['text']}» / «{P[m['j']]['text']}» — {m['why']}")
if st['breath']: print(f"🌬️ السكتات أطول من {MINP:.2f}ث تقصّرت لـ{st['breath']:.2f}ث")
else: print('🌬️ السكتات كما هي (breath off)')
print(f'⏱️ المدة: {SRC_DUR:.1f}ث ← {new_dur:.1f}ث' + ('' if not full else ' (الأصل كامل)'))
if os.path.isfile(todo): print('↻ الفيديو تبدّل — الخطوات بعده (transcribe، caps، masks…) لازم تنعاد عليه')
