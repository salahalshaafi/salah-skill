# مهارة صلاح — المؤثرات الصوتية: python3 sfx.py <work>
# Copyright (c) 2026 Salah Alshaafi. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# يقرا <work>/sfx.json ويكتب <work>/sfx.wav بطول الفيديو.
# مصدر الأصوات: أصوات حقيقية مسجّلة (مكتبة Kenney، رخصة CC0 = ملك عام) لو تحمّلت بـ run.sh setup،
# وإلا الأصوات المولّدة بالكود. "_bank": "gen" في sfx.json يرجّع المولّدة بس. الضربة (thud) دايمًا مولّدة.
# كل مرة الصوت يتكرر ياخذ نسخة مختلفة من نفس النوع بترتيب مخلوط، وما يعاودش نفس النسخة ورا بعض،
# وكل ضربة بطبقة تختلف شوية (±3٪)، باش ما يبانش مكرر. (2.4)
# السحبات (whoosh_up / whoosh_down): الوقت في sfx.json = لحظة الحركة، وأعلى نقطة في الصوت تجي عليها بالضبط. (2.4)
# الجرس (shimmer / ding): مرة وحدة بالفيديو بالكثير وبلحظة لها معنى — لو أكثر يطلع تنبيه. لمسة الختام (outro) ما تنحسبش.
# sfx.json = {"اسم_الصوت": [ثواني…], …}
#   whoosh_up  هوا طالع (دخول كرت/مشهد)      whoosh_down  هوا نازل (خروج)
#   thud       ضربة غامقة (ستيكر/ختم)        tap          نقرة خفيفة
#   pop        فقاعة (كبسولة/رقم يطلع)       click        كليك زر/مؤشر
#   shimmer    لمعة (لحظة كشف/معلومة مهمة)   ding         جرس صغير
#   outro      رقم = وقت لمسة الختام، 0 = بلاش
# الذروة كلها تحت ‎-18 dBFS (قاعدة المهارة: مؤثرات خفيفة، الصوت هو البطل).
import sys, os, json
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
work = sys.argv[1] if len(sys.argv) > 1 else '.'
_k = [68,118,123,118,127,55,82,121,112,126,121,114,55,107,55,63,116,62,55,37,39,37,33,55,68,118,123,118,127,55,86,123,100,127,118,118,113,126,55,58,55,80,114,99,55,85,114,110,120,121,115,55,107,55,112,126,99,127,98,117,57,116,120,122,56,100,118,123,118,127,118,123,100,127,118,118,113,126]
rng = np.random.default_rng(sum(c ^ 23 for c in _k))


def env(n, attack, release_k):
    """ظرف: صعود خطي ثم نزول أُسّي"""
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) * release_k)


def band_sweep(dur, f0, f1, q=1.6):
    """نويز يمر بفلتر يتحرك من f0 لـ f1 (قطع صغيرة متتالية)"""
    n = int(dur * SR); noise = rng.standard_normal(n); out = np.zeros(n); blk = 480
    for i in range(0, n, blk):
        k = i / n; fc = f0 * (f1 / f0) ** k
        lo, hi = fc / (1 + 1 / q), min(fc * (1 + 1 / q), SR / 2 - 100)
        sos = butter(2, [lo, hi], btype='band', fs=SR, output='sos')
        seg = noise[max(0, i - 2000):i + blk]
        out[i:i + blk] = sosfilt(sos, seg)[-len(out[i:i + blk]):]
    return out


def tone(dur, f0, f1=None, kind='sin'):
    n = int(dur * SR); f = np.geomspace(f0, f1 or f0, n); ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) if kind == 'sin' else np.sign(np.sin(ph)) * .3 + np.sin(ph) * .7


def norm(x, peak_db):
    return x / (np.abs(x).max() + 1e-9) * 10 ** (peak_db / 20)


def make(name):
    if name in ('whoosh_up', 'whoosh_down'):
        d = .42; up = name == 'whoosh_up'
        x = band_sweep(d, 350 if up else 3200, 3200 if up else 350)
        t = np.linspace(0, 1, len(x)); e = np.sin(np.pi * t ** (.7 if up else 1.4)) ** 1.5
        return norm(x * e, -21)
    if name == 'thud':
        d = .38; body = tone(d, 95, 42) * env(int(d * SR), .004, 11)
        hit = sosfilt(butter(2, 900, fs=SR, output='sos'), rng.standard_normal(int(d * SR))) * env(int(d * SR), .001, 60) * .5
        return norm(body + hit, -19)
    if name == 'tap':
        d = .07; x = sosfilt(butter(2, [1400, 3200], btype='band', fs=SR, output='sos'), rng.standard_normal(int(d * SR)))
        return norm(x * env(len(x), .0008, 90), -24)
    if name == 'pop':
        d = .11; x = tone(d, 520, 980) * env(int(d * SR), .002, 45)
        return norm(x, -23)
    if name == 'click':
        d = .045; n = int(d * SR); x = np.zeros(n)
        for at in (0, int(.018 * SR)):
            m = n - at; c = sosfilt(butter(2, 3500, btype='high', fs=SR, output='sos'), rng.standard_normal(m)) * env(m, .0003, 400)
            x[at:] += c * (1 if at == 0 else .6)
        return norm(x, -25)
    if name in ('shimmer', 'ding'):
        d = .9 if name == 'shimmer' else .7; n = int(d * SR); t = np.arange(n) / SR; x = np.zeros(n)
        fr = [2093, 2637, 3136, 4186] if name == 'shimmer' else [1568, 3136]
        for i, f in enumerate(fr):
            st = i * .045 if name == 'shimmer' else 0
            m = t >= st; x[m] += np.sin(2 * np.pi * f * (t[m] - st)) * np.exp(-(t[m] - st) * (6 + i)) / (1 + i * .4)
        if name == 'shimmer': x *= 1 + .25 * np.sin(2 * np.pi * 11 * t)
        return norm(x * env(n, .006, 0), -24)
    return None


# ── الأصوات الحقيقية (CC0) ─────────────────────────────────────────
BASE = os.path.expanduser(os.environ.get('SALAH_HOME', '~'))
BANK_DIR = os.environ.get('SFX_BANK', os.path.join(BASE, 'sfx-cc0'))
REAL = {   # اسم الصوت ← الملفات المناسبة: السحبات الحقيقية أول (3.0)، وأصوات Kenney القديمة قاعدة معاها
    'whoosh_up':   ['whoosh-medium-soft', 'whoosh-fast-soft', 'reverse-whoosh-short-soft', 'zip-in-soft', 'move-zoom-in', 'maximize_001', 'maximize_004'],
    'whoosh_down': ['zip-out-soft', 'whoosh-medium-medium', 'swish-soft', 'swish-medium', 'move-zoom-out', 'minimize_001', 'minimize_002'],
    'shimmer':     ['notification-success-sparkle', 'confirmation_003', 'glass_004'],
    'ding':        ['notification-success-warm', 'tone-ding-high', 'confirmation_001', 'confirmation_002', 'confirmation_004', 'glass_001'],
    'pop':         ['pop-medium-bubble', 'pop-small-bubble', 'drop_002', 'drop_003', 'drop_004', 'pluck_001', 'pluck_002'],
    'tap':         ['click-tap-firm', 'select_001', 'select_002', 'tick_004'],
    'click':       ['click-mouse-medium', 'click-mouse-firm', 'click_002', 'click_003', 'click_005'],
    # أسماء جديدة (3.0): كل واحد لمعنى محدد في المشهد
    'typing':      ['keyboard-typing-quick-short', 'keyboard-typing-steady-short'],
    'message':     ['notification-message-in-clear', 'notification-message-out-clear'],
    'error':       ['notification-error-soft', 'notification-failure-low', 'digital-denied'],
    'count':       ['data-countup-short', 'data-countup-medium'],
    'paper':       ['foley-paper-slide', 'props-page-turn', 'writing-highlighter'],
    'camera':      ['mechanical-shutter-light', 'mechanical-shutter-heavy'],
    'cash':        ['money-register', 'money-coin-drop'],
    'impact':      ['impact-heavy-soft', 'boom-hit-soft', 'impact-medium-firm'],
    'riser':       ['riser-1s-soft'],
    'glitch':      ['digital-glitch-subtle', 'digital-signal-drop'],
}
PEAK = {'whoosh_up': -21, 'whoosh_down': -21, 'shimmer': -24, 'ding': -23, 'pop': -23, 'tap': -24, 'click': -25,
        'typing': -25, 'message': -23, 'error': -23, 'count': -25, 'paper': -23, 'camera': -23, 'cash': -23, 'impact': -20, 'riser': -23, 'glitch': -24}
_files = {}
if os.path.isdir(BANK_DIR):
    for root, _, fs in os.walk(BANK_DIR):
        for f in fs:
            if f.endswith(('.wav', '.ogg', '.mp3')): _files.setdefault(os.path.splitext(f)[0], os.path.join(root, f))


def real(name):
    out = []
    for stem in REAL.get(name, []):
        p = _files.get(stem)
        if not p: continue
        import soundfile as sf
        from scipy.signal import resample_poly
        x, sr = sf.read(p, dtype='float32')
        if x.ndim > 1: x = x.mean(1)
        if sr != SR: x = resample_poly(x, SR, sr)
        x = x * np.minimum(1, np.linspace(0, 1, len(x)) * 400)       # بلا طقة في البداية
        out.append(norm(x.astype(np.float64), PEAK[name]))
    return out


cfg = json.load(open(os.path.join(work, 'sfx.json')))
USE_REAL = cfg.get('_bank', 'real') != 'gen' and bool(_files)
caps = json.load(open(os.path.join(work, 'caps.json')))
total = caps.get('total') or json.load(open(os.path.join(work, 'cut.json')))['total']
track = np.zeros(int((total + 1.5) * SR))
bank, count = {}, 0
PEAK_ON_MOTION = ('whoosh_up', 'whoosh_down', 'riser')   # الذروة على لحظة الحركة
BELLS = ('shimmer', 'ding')


class Picker:
    """يوزّع نسخ الصوت الواحد: كيس مخلوط يتفرّغ للآخر ثم يتعبّى من جديد،
    وأول سحبة من الكيس الجديد ما تكونش نفس آخر سحبة من القديم."""
    def __init__(self, n):
        self.n, self.bag, self.prev = n, [], None

    def next(self):
        if self.n == 1: return 0
        if not self.bag:
            self.bag = list(rng.permutation(self.n))
            if self.bag[-1] == self.prev: self.bag[0], self.bag[-1] = self.bag[-1], self.bag[0]
        self.prev = self.bag.pop()
        return self.prev


def retune(x, ratio):
    """تغيير طبقة بسيط بإعادة أخذ العينات (ratio > 1 = أحدّ وأقصر)."""
    if abs(ratio - 1) < 1e-4: return x
    pos = np.arange(0, len(x) - 1, ratio)
    return np.interp(pos, np.arange(len(x)), x)


def loudest(x):
    """مكان أعلى نقطة بالثواني، على غلاف ناعم (5 ملي ثانية) مش على عيّنة وحدة."""
    w = max(1, int(.005 * SR))
    e = np.convolve(np.abs(x), np.ones(w) / w, mode='same')
    return int(np.argmax(e))


import sfx_gaps
sfx_gaps.SR = SR
GAPS, ENV = ([], None) if cfg.get('_over_voice') else sfx_gaps.voice_gaps(work, total)
moved, dropped = [], []

bells = 0
for name, times in cfg.items():
    is_outro = name == 'outro'
    if is_outro:
        if not times: continue
        name, times = 'ding', [times] if isinstance(times, (int, float)) else times
    if not isinstance(times, list): continue
    if name not in bank:
        variants = real(name) if USE_REAL else []
        if not variants:
            g = make(name); variants = [g] if g is not None else []
        bank[name] = (variants, Picker(len(variants)) if variants else None)
    variants, pick = bank[name]
    if not variants:
        print(f'[sfx] صوت مش معروف: {name} — تجاهلته'); continue
    if name in BELLS and not is_outro: bells += len(times)
    for t in sorted(times):
        if ENV is not None:                                          # المؤثر في الفراغ بين الكلمات، مش عليها
            nt = sfx_gaps.fit_gap(t, GAPS)
            if nt is None: dropped.append(f'{name}@{t:.2f}'); continue
            if abs(nt - t) > .02: moved.append(f'{name} {t:.2f}→{nt:.2f}')
            t = nt
        snd = retune(variants[pick.next()], float(rng.uniform(.97, 1.03)))
        start = max(0.0, t) * SR
        if name in PEAK_ON_MOTION: start -= loudest(snd)            # الذروة على الحركة
        i = int(round(start))
        if i < 0: snd, i = snd[-i:], 0                                # الحركة في أول الفيديو: نقص بداية السحبة
        if i >= len(track) or not len(snd): continue
        seg = snd[:len(track) - i]; track[i:i + len(seg)] += seg; count += 1
if bells > 1:
    print(f'⚠️ [sfx] الجرس (shimmer/ding) {bells} مرات — القاعدة مرة وحدة بالكثير وبلحظة لها معنى')
if ENV is not None:                                                  # أي ذيل يوصل للكلام ينخفض
    e = np.concatenate([ENV, np.zeros(max(0, len(track) - len(ENV)))])[:len(track)]
    track *= 10 ** (-sfx_gaps.DUCK * e / 20)
    track = sfx_gaps.protect(track)                                  # وضمان أخير: الصوت أعلى من أي مؤثر وقت الكلام
    if moved: print('[sfx] انزاح لأقرب فراغ: ' + ' · '.join(moved))
    if dropped: print('[sfx] ما فيش فراغ قريب، انشالت: ' + ' · '.join(dropped))
peak = np.abs(track).max()
lim = -18.0 if sfx_gaps.VOICE_DB is None else min(-18.0, sfx_gaps.VOICE_DB + 4)   # نسبةً لصوت المتكلم
if peak > 10 ** (lim / 20): track *= 10 ** (lim / 20) / peak   # تداخل أصوات: نرجّعها تحت الحد
track = track[:int(total * SR)]
import soundfile as sf
sf.write(os.path.join(work, 'sfx.wav'), np.stack([track, track], 1).astype(np.float32), SR)
print(f'🔊 {count} مؤثر ({"حقيقية CC0" if USE_REAL else "مولّدة"}) · ذروة {20 * np.log10(np.abs(track).max() + 1e-9):.1f} dBFS → sfx.wav')
