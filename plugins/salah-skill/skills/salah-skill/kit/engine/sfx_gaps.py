# مهارة صلاح — المؤثر عمره ما يغطي على الكلام
# Copyright (c) 2026 Salah Alshaafi. All rights reserved (LICENSE).
import os, subprocess
import numpy as np

SR = 48000
# ── قاعدة صلاح (22 ديسمبر 2026): المؤثر عمره ما يجي مع كلمة ──
# كل مؤثر يتقدّم أو يتأخر لأقرب فراغ بين الكلمات. ما فيش فراغ قريب = المؤثر ينشال.
# وأي جزء منه يوصل للكلام ينخفض DUCK dB تلقائيًا. (تعطيل: "_over_voice": true)
LEVEL = None      # مستوى صوت المتكلم كل 10 ملي ثانية
VOICE_DB = None   # مستوى صوت المتكلم (90% من أجزاء الكلام)
GAP_MIN, REACH, DUCK = 0.08, 0.40, 30.0


def gaps_of(act, N):
    gaps, i = [], 0
    while i < N:
        if not act[i]:
            j = i
            while j < N and not act[j]:
                j += 1
            if (j - i) / 100 >= GAP_MIN:
                gaps.append((i / 100, j / 100))
            i = j
        else:
            i += 1
    return gaps


def voice_gaps(work, total):
    """يرجّع (الفراغات [(بداية، نهاية)…]، غلاف النشاط الصوتي لكل عيّنة 0..1)."""
    src = next((os.path.join(work, f) for f in ('cutz.mp4', 'voice_src.m4a', 'src.mp4') if os.path.exists(os.path.join(work, f))), None)
    if not src:
        return [], None
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    h = SR // 100
    n = len(x) // h
    db = 10 * np.log10((x[:n * h].reshape(n, h) ** 2).mean(1) + 1e-10)
    global VOICE_DB, LEVEL
    VOICE_DB = float(np.percentile(db, 90))
    LEVEL = db
    act = db > VOICE_DB - 22
    N = int((total + 1.5) * 100)
    act = np.concatenate([act, np.zeros(max(0, N - n), bool)])[:N]
    gaps = gaps_of(act, N)
    lo = db > np.percentile(db, 90) - 30                       # أطراف الكلمة الخافتة تتحسب كلام
    lo = np.concatenate([lo, np.zeros(max(0, N - n), bool)])[:N]
    near = act | np.roll(act, 1) | np.roll(act, -1) | np.roll(act, 2) | np.roll(act, -2)
    wide = act | (lo & near) | np.roll(act, 1) | np.roll(act, -1)
    q = np.ones(N, bool)                                       # يتفتح في الفراغات الحقيقية بس
    for ga, gb in gaps_of(act, N):
        q[int(round(ga * 100)):int(round(gb * 100))] = False
    env = np.repeat((wide | q).astype(float), h)
    k = np.hanning(int(.024 * SR))
    env = np.minimum(1, np.convolve(env, k / k.sum(), 'same') * 1.6)   # نعومة ~12ms حوالين الكلمة
    return gaps, env


def fit_gap(t, gaps):
    """أقرب فراغ للحظة t: لو t داخل فراغ يقعد، وإلا يتقدّم (المفضّل) أو يتأخر."""
    best = None
    for a, b in gaps:
        at = min(max(t, a + .015), max(a + .015, b - .05))
        cost = abs(at - t) + (.05 if at > t else 0) - min(.06, (b - a) * .2)
        if abs(at - t) <= REACH and (best is None or cost < best[0]):
            best = (cost, at)
    return None if best is None else best[1]


def protect(track, margin=19.0):
    """الضمان الأخير (3.0): نقيس المؤثر النهائي ضد الصوت كل 10 ملي ثانية،
    وأي مكان يقرّب فيه من الكلام أكثر من margin ينخفض بالقدر الناقص بالضبط."""
    if LEVEL is None:
        return track
    h = SR // 100
    n = min(len(track) // h, len(LEVEL))
    if n < 3:
        return track
    fx = 10 * np.log10((track[:n * h].reshape(n, h) ** 2).mean(1) + 1e-12)
    v = LEVEL[:n]
    talk = v > VOICE_DB - 24
    spread = lambda a, f: f(np.stack([np.roll(a, k) for k in (-2, -1, 0, 1, 2)]), axis=0)   # ±20 ملي ثانية
    floor = spread(np.where(talk, v, 99.0), np.min)              # أهدى كلام قريب
    cut = np.where(floor < 90, np.maximum(0, fx - (floor - margin)), 0)
    cut = spread(cut, np.max)
    at = (np.arange(n) + .5) * h
    return track * 10 ** (-np.interp(np.arange(len(track)), at, cut) / 20)
