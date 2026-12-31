# مهارة صلاح — مطابقة اللقطات المدخّلة مع تصوير صلاح: python3 match.py <work> <صورة|مقطع…>
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# أي لقطة تدخل الفيديو (صورة مكان، دراسة، مقطع B-roll، لقطة مولّدة) لازم تبان من نفس الدنيا اللي فيها صلاح بسيارته.
# الأداة تقيس الطرفين بنفس الطريقة (بعد ما تصغّرهم لنفس المقاس، وبتجاهل الإطار الأسود حوالين الصورة):
#   الإضاءة (متوسط) · التباين (انتشار) · مستوى الأسود والأبيض · التشبّع · الدفا (أحمر مقابل أزرق) · الحدّة
# وتقترح فلتر كانفس واحد (brightness/contrast/saturate، وblur لو اللقطة أحدّ من الكاميرا) يقرّبها،
# وتجرّبه على اللقطة نفسها وتطبع القياس بعده. النتيجة في match.json ← MV.fit('اسم.png') في scenes.js.
# لقطة شاشة لموقع (واجهة بيضاء) مش لازم تطابق: الأداة تعلّمها «واجهة» وما تقترحش تغميقها.
import sys, os, json, subprocess
import numpy as np, cv2

OK, WARN = '✅', '⚠️'
IMG = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
SIDE = 360                                         # كل القياسات على نسخة عرضها 360 — الحدّة تنقارن بنفس المقاس

def frames_of(path, n=8):
    """صور RGB من ملف: الصورة نفسها، أو n فريمات موزّعة من مقطع (مش من أوله ولا آخره)."""
    if path.lower().endswith(IMG):
        im = cv2.imread(path, cv2.IMREAD_COLOR)
        return [im[:, :, ::-1]] if im is not None else []
    cap = cv2.VideoCapture(path); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0; out = []
    for i in range(n):
        if total: cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * (i + .5) / n))
        ok, im = cap.read()
        if ok: out.append(im[:, :, ::-1])
    cap.release(); return out

def trim_border(im):
    """يشيل الإطار الأسود أو الأبيض الثابت (letterbox) باش ما يخرّبش المتوسط."""
    g = im.mean(axis=2)
    rows = np.where((g.std(axis=1) > 3))[0]; cols = np.where((g.std(axis=0) > 3))[0]
    if len(rows) < 10 or len(cols) < 10: return im
    return im[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]

def small(im):
    h, w = im.shape[:2]; s = SIDE / w
    return cv2.resize(im, (SIDE, max(8, int(h * s))), interpolation=cv2.INTER_AREA)

def stats(im):
    """قياس صورة RGB (0..255) → قاموس أرقام بنفس المقياس للطرفين."""
    f = small(trim_border(im)).astype(np.float32) / 255
    Y = .2126 * f[..., 0] + .7152 * f[..., 1] + .0722 * f[..., 2]
    mx, mn = f.max(axis=2), f.min(axis=2)
    sat = np.where(mx > 1e-3, (mx - mn) / np.maximum(mx, 1e-3), 0)
    lap = cv2.Laplacian((Y * 255).astype(np.uint8), cv2.CV_64F)
    # واجهة موقع: لون فاتح واحد (الخلفية) ماسك جزء كبير ومسطّح تمامًا — الصورة المحروقة فيها تدرّج وحبيبات حتى في الأبيض
    q = (f * 15).round().astype(np.int32); code = q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]
    vals, cnt = np.unique(code, return_counts=True); top = vals[cnt.argmax()]
    local = cv2.blur(Y * Y, (5, 5)) - cv2.blur(Y, (5, 5)) ** 2
    plain = float(((code == top) & (local < 1e-5)).mean())
    light = (top // 256 + top // 16 % 16 + top % 16) / 45 > .8
    white = plain if light else 0.0
    return {'luma': float(Y.mean()), 'contrast': float(Y.std()), 'black': float(np.percentile(Y, 2)), 'white': float(np.percentile(Y, 98)),
            'sat': float(sat.mean()), 'warm': float((f[..., 0] - f[..., 2]).mean()), 'sharp': float(np.sqrt(lap.var())), 'paper': white, 'clip': float((Y > .985).mean())}

def mean_stats(ims):
    S = [stats(i) for i in ims]
    return {k: float(np.median([s[k] for s in S])) for k in S[0]} if S else None

def apply_filter(im, b, c, s):
    """نفس حساب فلاتر الكانفس بالترتيب brightness → contrast → saturate (على قيم sRGB)."""
    f = im.astype(np.float32) / 255 * b
    f = (f - .5) * c + .5
    L = .2126 * f[..., 0:1] + .7152 * f[..., 1:2] + .0722 * f[..., 2:3]
    f = L + (f - L) * s
    return (np.clip(f, 0, 1) * 255).astype(np.uint8)

def fit(ims, ref):
    """أصغر تعديل يوصّل الإضاءة والتباين والتشبّع لتصوير صلاح، بحدود ما تشوّهش الصورة."""
    b = c = s = 1.0
    for _ in range(4):                                  # كل جولة تصلّح وحدة والباقي ثابت — تتقارب في 3–4 جولات
        cur = mean_stats([apply_filter(i, b, c, s) for i in ims])
        b = float(np.clip(b * ref['luma'] / max(cur['luma'], 1e-3), .72, 1.3))
        cur = mean_stats([apply_filter(i, b, c, s) for i in ims])
        c = float(np.clip(c * ref['contrast'] / max(cur['contrast'], 1e-3), .75, 1.3))
        cur = mean_stats([apply_filter(i, b, c, s) for i in ims])
        s = float(np.clip(s * ref['sat'] / max(cur['sat'], 1e-3), .6, 1.5))
    return round(b, 2), round(c, 2), round(s, 2)

def verdict(a, ref):
    """فروقات تبان للعين (العتبات من تجربة: أقل منها ما تنلاحظش في ريل على تلفون)."""
    d = []
    if abs(a['luma'] - ref['luma']) > .07: d.append('أفتح' if a['luma'] > ref['luma'] else 'أغمق')
    if a['contrast'] / max(ref['contrast'], 1e-3) > 1.3: d.append('تباينها أقوى')
    elif a['contrast'] / max(ref['contrast'], 1e-3) < .75: d.append('باهتة')
    if a['sat'] / max(ref['sat'], 1e-3) > 1.35: d.append('ألوانها أقوى')
    elif a['sat'] / max(ref['sat'], 1e-3) < .65: d.append('ألوانها أبهت')
    if a['warm'] - ref['warm'] > .06: d.append('أدفى')
    elif ref['warm'] - a['warm'] > .06: d.append('أبرد (أزرق)')
    if a['clip'] > .15 and a['clip'] > ref['clip'] * 2: d.append(f"الأبيض محروق ({a['clip'] * 100:.0f}٪ — الفلتر ما يرجّعهش)")
    r = a['sharp'] / max(ref['sharp'], 1e-3)
    if r > 1.8: d.append('أحدّ برشا من الكاميرا (تبان ملصوقة)')
    elif r < .45: d.append('مغبّشة — دوّر نسخة أعلى دقة')
    return d

def main():
    if len(sys.argv) < 3:
        print('الاستخدام: bash run.sh match <صورة|مقطع…>   (داخل شغل فيديو بعد init)'); sys.exit(1)
    work = os.path.abspath(sys.argv[1]); args = sys.argv[2:]
    force = {a.split('=', 1)[1] for a in args if a.startswith('--as=')}          # --as=photo أو --as=ui يغلب التخمين
    force = next(iter(force), None); files = [a for a in args if not a.startswith('--')]
    vfr = os.path.join(work, 'vfr')
    names = sorted(f for f in os.listdir(vfr) if f.endswith('.jpg')) if os.path.isdir(vfr) else []
    if not names: print('❌ ما فيش فريمات في vfr — شغّل bash run.sh init <الفيديو> أول'); sys.exit(1)
    pick = [names[int(len(names) * (i + .5) / 12)] for i in range(min(12, len(names)))]
    ref = mean_stats([cv2.imread(os.path.join(vfr, n))[:, :, ::-1] for n in pick])
    out_p = os.path.join(work, 'match.json')
    old = json.load(open(out_p, encoding='utf-8')) if os.path.isfile(out_p) else {}
    res = {'ref': {k: round(v, 3) for k, v in ref.items()}, 'assets': old.get('assets', {})}
    print(f"🎥 تصوير صلاح: إضاءة {ref['luma']:.2f} · تباين {ref['contrast']:.2f} · تشبّع {ref['sat']:.2f} · حدّة {ref['sharp']:.1f}\n")
    for p in files:
        ims = frames_of(p)
        if not ims: print(f'❌ {p}: ما قدرتش نقرا الملف'); continue
        a = mean_stats(ims); key = os.path.basename(p)
        if force == 'ui' or (force != 'photo' and a['paper'] > .45):                           # واجهة موقع بيضاء: داخل كرت، مش لازم تطابق الإضاءة
            res['assets'][key] = {'kind': 'ui', 'filter': 'none', 'notes': ['واجهة — داخل كرت، ما تتغمّقش']}
            print(f"🖥️  {key}: واجهة ({a['paper'] * 100:.0f}٪ خلفية فاتحة مسطّحة) — تقعد كما هي داخل الكرت · مش واجهة؟ --as=photo"); continue
        d = verdict(a, ref); b, c, s = fit(ims, ref)
        parts = [f'brightness({b})' if b != 1 else '', f'contrast({c})' if c != 1 else '', f'saturate({s})' if s != 1 else '']
        if a['sharp'] / max(ref['sharp'], 1e-3) > 1.8: parts.append('blur(0.6px)')
        flt = ' '.join(x for x in parts if x) or 'none'
        after = mean_stats([apply_filter(i, b, c, s) for i in ims]); left = [x for x in verdict(after, ref) if 'حدّ' not in x and 'مغبّشة' not in x and 'محروق' not in x]
        res['assets'][key] = {'kind': 'photo', 'filter': flt, 'notes': d, 'left': left,
                              'before': {k: round(v, 3) for k, v in a.items()}, 'after': {k: round(v, 3) for k, v in after.items()}}
        state = OK if not d else WARN
        print(f"{state} {key}: " + ('تركب على التصوير' if not d else '، '.join(d)))
        if d:
            print(f"   الفلتر: X.filter = MV.fit('{key}')  ← {flt}")
            print(f"   بعده: إضاءة {a['luma']:.2f}→{after['luma']:.2f} · تباين {a['contrast']:.2f}→{after['contrast']:.2f} · تشبّع {a['sat']:.2f}→{after['sat']:.2f}"
                  + (f"  · باقي: {'، '.join(left)} (صلّحها بالبرومبت أو دوّر لقطة ثانية)" if left else ''))
    json.dump(res, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'\n💾 {out_p}')

if __name__ == '__main__':
    main()
