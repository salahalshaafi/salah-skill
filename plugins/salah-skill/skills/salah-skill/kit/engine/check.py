# مهارة صلاح — الفحص النهائي قبل التسليم: python3 check.py <work> [ملف.mp4]
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# يفحص الريل الجاهز (الافتراضي ad-master.mp4 في مجلد الشغل) ويطبع جدول:
#   ✅ سليم · ⚠️ شوفها بعينك · ❌ لا تسلّم (يطلع بالرمز 3).
# الفحوص: الشكل والترميز · الصوت والصورة بنفس المدة · ألوان HDR · فك الملف كامل · فريمات سودا · تجمّد ·
#         سكتات صوت · مستوى الصوت (-14 LUFS) · لقطات فاضية · الكابشن مع المدة · الغلاف وملف الترجمة ·
#         ولا حرف على الوجه (faceguard) · عدد فريمات الرسم · تنبيهات المحرّك من الرسم ·
#         الأدوات (deps.json) · اللقطات المدخّلة اللي ما تطابقتش (match.json). ويكتب check.json في مجلد الشغل.
import sys, os, re, json, subprocess  # بلا مكتبات برّا غير numpy
import numpy as np

work = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
F = sys.argv[2] if len(sys.argv) > 2 else os.path.join(work, 'ad-master.mp4')
OK, WARN, FAIL = '✅', '⚠️', '❌'
rows = []
def note(state, name, msg): rows.append({'state': state, 'name': name, 'msg': msg})
def sh(*cmd, binary=False):
    return subprocess.run(list(cmd), capture_output=True, stdin=subprocess.DEVNULL, **({} if binary else {'text': True, 'errors': 'replace'}))
def load(name):
    p = os.path.join(work, name)
    return json.load(open(p, encoding='utf-8')) if os.path.isfile(p) else None
def spans(L): return '، '.join(f'{a:.1f}–{b:.1f}ث' for a, b in L[:4]) + (' …' if len(L) > 4 else '')

def finish():
    w = max(len(r['name']) for r in rows) if rows else 0
    print(f'\n🔎 الفحص النهائي — {os.path.basename(F)}')
    for r in rows: print(f"{r['state']}  {r['name'].ljust(w)}  {r['msg']}")
    bad = sum(r['state'] == FAIL for r in rows); warn = sum(r['state'] == WARN for r in rows)
    print('\n' + (f'❌ {bad} مشكلة لازم تتصلّح قبل التسليم' if bad else ('⚠️ جاهز، بس شوف التنبيهات' if warn else '✅ جاهز للتسليم')))
    json.dump({'file': F, 'fail': bad, 'warn': warn, 'checks': rows}, open(os.path.join(work, 'check.json'), 'w'), ensure_ascii=False, indent=1)
    sys.exit(3 if bad else 0)

if not os.path.exists(F):
    note(FAIL, 'الملف', f'ما لقيتش {F} — شغّل bash run.sh encode'); finish()

# 1) الشكل — ffprobe بصيغة مفتاح=قيمة، لكل مسار قاموس
def probe(kind):
    out = sh('ffprobe', '-v', 'error', '-select_streams', kind, '-show_entries',
             'stream=codec_name,width,height,pix_fmt,avg_frame_rate,duration,color_space,color_transfer,color_primaries',
             '-of', 'default=nw=1', F).stdout
    d = dict(l.split('=', 1) for l in out.splitlines() if '=' in l)
    return d or None
v, a = probe('v:0'), probe('a:0')
if not v: note(FAIL, 'الشكل', 'الملف ما فيهش صورة أو مكسور'); finish()
num = lambda x, d=0.0: float(x) if x not in (None, 'N/A', '') else d
def rate(r):
    p, _, q = str(r).partition('/')
    return num(p) / num(q, 1) if num(q, 1) else 0.0
dur = num(sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', F).stdout.strip(), num(v.get('duration')))
fps = rate(v.get('avg_frame_rate'))
for k in ('width', 'height'): v[k] = int(num(v.get(k)))
issues = []
if (v.get('width'), v.get('height')) != (1080, 1920): issues.append(f"المقاس {v.get('width')}×{v.get('height')} (المطلوب 1080×1920)")
if v.get('codec_name') != 'h264': issues.append(f"الترميز {v.get('codec_name')}")
if v.get('pix_fmt') != 'yuv420p': issues.append(f"{v.get('pix_fmt')} — بعض الجوالات ما تعرضهش")
if abs(fps - 30) > .5: issues.append(f'{fps:.2f} فريم/ث (المطلوب 30)')
note(WARN if issues else OK, 'الشكل', ' · '.join(issues) or f'1080×1920 · h264 · 30 فريم · {dur:.1f}ث')
if dur < 1: note(FAIL, 'المدة', f'{dur:.2f}ث — الملف تقريبًا فاضي')

# 2) الصوت مع الصورة
if not a: note(FAIL, 'الصوت', 'الريل صامت — ما فيهش مسار صوت')
else:
    gap = abs(num(v.get('duration'), dur) - num(a.get('duration'), dur))  # مدة كل مسار لحاله
    note(FAIL if gap > .8 else WARN if gap > .2 else OK, 'المزامنة', f'فرق مدة الصوت عن الصورة {gap:.2f}ث')

# 3) الألوان
trc = v.get('color_transfer')
if trc in ('smpte2084', 'arib-std-b67'): note(FAIL, 'الألوان', f'HDR ({trc}) تسرّب للملف — الألوان تطلع باهتة')
elif v.get('color_space') != 'bt709' or v.get('color_primaries') != 'bt709': note(WARN, 'الألوان', f"الوسوم {v.get('color_space')}/{v.get('color_primaries')}/{trc} (المتوقع bt709)")
else: note(OK, 'الألوان', 'bt709 بلا HDR')

# 4) فك الملف كامل + تحليل الصورة والصوت بمرور واحد
cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'info', '-i', F, '-vf', 'blackdetect=d=0.15:pix_th=0.08,freezedetect=n=0.002:d=2']
if a: cmd += ['-af', 'silencedetect=n=-48dB:d=1.2']
log = sh(*cmd, '-f', 'null', '-').stderr
errs = [l for l in log.splitlines() if re.search(r'error|corrupt|invalid', l, re.I) and 'detect' not in l]
note(FAIL if errs else OK, 'الفك', (f'{len(errs)} خطأ: ' + errs[0][:120]) if errs else 'الملف ينفك كامل بلا أخطاء')

def periods(kind):
    """فترات الكاشف (black/freeze/silence) من السجل: كل start يتقفل بأقرب end بعده، وإلا لآخر الفيديو."""
    res, open_at = [], None
    for name, val in re.findall(r'\b%s_(start|end)\s*:\s*(-?[\d.]+)' % kind, log):
        if name == 'start': open_at = max(0.0, float(val))
        elif open_at is not None: res.append((open_at, float(val))); open_at = None
    if open_at is not None: res.append((open_at, dur))
    return res
blk = periods('black')
cover_black = [b for b in blk if b[0] < .05]
long_black = [b for b in blk if b[1] - b[0] >= 1.5]
if cover_black: note(FAIL, 'السواد', f'أول فريم أسود ({cover_black[0][1]:.2f}ث) — الغلاف ما دخلش')
elif long_black: note(FAIL, 'السواد', f'سواد طويل {spans(long_black)} — مشهد طاح أو لقطة فاضية ما تغطّتش')
elif blk: note(WARN, 'السواد', f'لحظات سودا قصيرة {spans(blk)} — لو مش انتقال مقصود شوفها')
else: note(OK, 'السواد', 'ما فيش فريمات سودا')

fz = periods('freeze')
fz = [f for f in fz if f[1] < dur - .3 or f[1] - f[0] > 3.5]          # كرت ختام ثابت قصير في الآخر عادي
if [f for f in fz if f[1] - f[0] >= 5]: note(FAIL, 'التجمّد', f'الصورة واقفة {spans(fz)} — فريمات الرسم ناقصة؟')
elif fz: note(WARN, 'التجمّد', f'الصورة ثابتة {spans(fz)}')
else: note(OK, 'التجمّد', 'الصورة تتحرك طول الفيديو')

if a:
    sil = periods('silence')
    head = [x for x in sil if x[0] < .1]
    mid = [x for x in sil if x[0] >= .1 and x[1] < dur - .5]
    if sum(y - x for x, y in sil) > dur * .85: note(FAIL, 'السكتات', 'الصوت صامت تقريبًا طول الفيديو')
    elif head: note(WARN, 'السكتات', f'أول {head[0][1]:.1f}ث بلا صوت — الهوك لازم يبدأ فورًا')
    elif mid: note(WARN, 'السكتات', f'سكتات طويلة {spans(mid)} — الصوت انقطع؟')
    else: note(OK, 'السكتات', 'ما فيش سكتات طويلة')

    # 5) مستوى الصوت (نفس قياس master.sh)
    ln = sh('ffmpeg', '-nostdin', '-hide_banner', '-i', F, '-vn', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-').stderr
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', ln, re.S)
    if not m: note(WARN, 'المستوى', 'ما قدرتش نقيس مستوى الصوت')
    else:
        L = json.loads(m.group(0)); I, TP = num(L.get('input_i'), -99), num(L.get('input_tp'), -99)
        msg = f'{I:.1f} LUFS · الذروة {TP:.1f} dBTP'
        if I < -28: note(FAIL, 'المستوى', msg + ' — الصوت واطي برشا')
        elif TP > -.2: note(FAIL, 'المستوى', msg + ' — الصوت يتكسّر (clipping)')
        elif abs(I + 14) > 1.5 or TP > -1: note(WARN, 'المستوى', msg + ' (الهدف -14 والذروة تحت -1)')
        else: note(OK, 'المستوى', msg)

# 6) لقطات موزّعة: فريم بلون واحد (أبيض/لون اللوحة) ما يمسكهش كاشف السواد
N = 12; fr = sh('ffmpeg', '-nostdin', '-v', 'error', '-i', F, '-vf', f'fps={N / max(dur, .1):.4f},scale=96:170,format=gray', '-f', 'rawvideo', '-', binary=True).stdout
px = np.frombuffer(fr, np.uint8); k = len(px) // (96 * 170)
flat = [i for i in range(k) if px[i * 96 * 170:(i + 1) * 96 * 170].std() < 2.5]
if not k: note(WARN, 'اللقطات', 'ما قدرتش نسحب لقطات')
elif flat: note(FAIL if len(flat) > 2 else WARN, 'اللقطات', f'{len(flat)} من {k} لقطة بلون واحد عند ' + '، '.join(f'{(i + .5) * dur / k:.1f}ث' for i in flat[:4]))
else: note(OK, 'اللقطات', f'{k} لقطة موزّعة كلها فيها محتوى')

# 7) الكابشن — كل مشكلة (مستوى، وصف)، والأسوأ يحدد الحالة
caps = load('caps.json')
if caps is None: note(WARN, 'الكابشن', 'ما لقيتش caps.json — تخطّيت فحص الكابشن')
elif not caps.get('cards'): note(FAIL, 'الكابشن', 'caps.json ما فيهش ولا كرت')
else:
    cards = sorted(caps['cards'], key=lambda c: c['s']); found = []
    tail = cards[-1]['e'] - dur
    if tail > .1: found.append((FAIL, f'الكلام يكمل {tail:.1f}ث بعد نهاية الملف'))
    broken = sum(1 for c in cards if c['e'] - c['s'] <= 0)
    if broken: found.append((FAIL, f'{broken} كرت مدته صفر أو سالبة'))
    stray = sum(1 for c in cards for w in c.get('w') or [] if not (c['s'] - .05 <= w['s'] and w['e'] <= c['e'] + .05))
    if stray: found.append((WARN, f'{stray} كلمة توقيتها برّا كرتها'))
    clash = sum(1 for p, q in zip(cards, cards[1:]) if q['s'] < p['e'] - .04)
    if clash: found.append((WARN, f'{clash} مرة كرتين فوق بعض'))
    flash = [c['s'] for c in cards if c['e'] - c['s'] < 1.0]
    if flash: found.append((WARN, f'{len(flash)} كرت يختفي في أقل من ثانية (من {flash[0]:.1f}ث)'))
    if not caps.get('aligned'): found.append((WARN, 'ما تضبطش على الموجة — شغّل bash run.sh align'))
    gap = abs(num(caps.get('total'), dur) - dur)
    if gap > .6: found.append((FAIL if gap > 2 else WARN, f'مدة caps.json تختلف عن الملف بـ{gap:.1f}ث'))
    state = FAIL if any(l == FAIL for l, _ in found) else WARN if found else OK
    nw = sum(len(c.get('w') or []) for c in cards)
    note(state, 'الكابشن', f'{len(cards)} كرت · {nw} كلمة — ' + (' · '.join(m for _, m in found) or 'التوقيت سليم'))

# 7ب) ولا حرف على الوجه (faceguard.json من run.sh check)
fg = load('faceguard.json')
if fg is None: note(WARN, 'الوجه', 'ما انفحصش (NOFACE=1، أو faceguard ما كملش — faceguard.log)')
elif not fg.get('checked'): note(WARN, 'الوجه', 'ما لقيتش وجه في الفريمات — شوف بعينك إن ما فيش كلام على وجهه')
else:
    S = [x for x in fg.get('samples', []) if x.get('cover') is not None]
    def runs(pred):
        out = []
        for x in S:
            if pred(x['cover']):
                if out and x['t'] - out[-1][1] <= .3: out[-1][1] = x['t']
                else: out.append([x['t'], x['t']])
        return out
    bad = runs(lambda c: .03 <= c < .6)          # حروف أو كابشن داخل الوجه
    whole = runs(lambda c: c >= .6)              # مشهد/كرت مغطّي الوجه كامل — غالبًا مقصود
    light = runs(lambda c: .01 <= c < .03)
    top = max((x['cover'] for x in S if .03 <= x['cover'] < .6), default=0)
    if bad: note(FAIL, 'الوجه', f"رسم أو كابشن على وجهه {spans(bad)} (لين {top * 100:.0f}٪ من الوجه) — ارفعه فوق الراس أو صغّره"
                 + (f' · وكرت مغطّيه كامل {spans(whole)}' if whole else ''))
    elif light or whole:
        msg = ([f'لمسة خفيفة على حافة الوجه {spans(light)}'] if light else []) + ([f'كرت مغطّي الوجه كامل {spans(whole)} — مقصود؟'] if whole else [])
        note(WARN, 'الوجه', ' · '.join(msg))
    else: note(OK, 'الوجه', f"{fg['checked']} فريم — ولا حرف على وجهه")

# 8) ملفات التسليم + الرسم
miss = [n for n in ('cover.png', os.path.splitext(os.path.basename(F))[0] + '.srt') if not os.path.isfile(os.path.join(work, n))]
note(WARN if miss else OK, 'التسليم', ('ناقص: ' + '، '.join(miss)) if miss else 'الغلاف وملف الترجمة موجودين')
outd = os.path.join(work, 'out')
if os.path.isdir(outd):
    have = len([f for f in os.listdir(outd) if f.endswith('.jpg')]); want = round(num((caps or {}).get('total'), dur) * 30)
    note(FAIL if want - have > 15 else WARN if want != have else OK, 'الرسم', f'{have} فريم مرسوم من {want}')
warns = set()
for lg in ('r1.log', 'r2.log'):
    p = os.path.join(work, lg)
    if os.path.isfile(p): warns |= {l.strip() for l in open(p, encoding='utf-8', errors='replace') if '[engine]' in l}
# 9) الأدوات (deps.py من run.sh check) واللقطات المدخّلة (match.py)
dp = load('deps.json')
if dp:
    bad_t = [r['name'] for r in dp.get('checks', []) if r['state'] != OK]
    note(WARN if bad_t else OK, 'الأدوات', ('شوف bash run.sh doctor: ' + '، '.join(bad_t)) if bad_t else 'كل الأدوات بنسخها الصح')
mt = load('match.json')
if mt and mt.get('assets'):
    scn = open(os.path.join(work, 'scenes.js'), encoding='utf-8', errors='replace').read() if os.path.isfile(os.path.join(work, 'scenes.js')) else ''
    used = {k: x for k, x in mt['assets'].items() if not scn or k in scn}          # اللي يستعمله الفيديو فعلًا
    fitted = lambda k: f"MV.fit('{k}')" in scn or f'MV.fit("{k}")' in scn
    off = [k for k, x in used.items() if x.get('kind') == 'photo' and x.get('notes') and scn and not fitted(k)]
    left = [k for k, x in used.items() if x.get('left') and (not scn or fitted(k))]
    if off: note(WARN, 'المطابقة', 'لقطات ما تركبش على التصوير وما عليهاش MV.fit: ' + '، '.join(off[:4]))
    elif left: note(WARN, 'المطابقة', 'بعد الفلتر باقي فرق: ' + '، '.join(f"{k} ({'، '.join(mt['assets'][k]['left'])})" for k in left[:3]))
    else: note(OK, 'المطابقة', f"{len(used)} لقطة مدخّلة تركب على التصوير")
if warns: note(WARN, 'المحرّك', f'{len(warns)} تنبيه من الرسم: ' + ' | '.join(sorted(warns))[:220])
elif os.path.isfile(os.path.join(work, 'r1.log')): note(OK, 'المحرّك', 'الرسم بلا تنبيهات')
finish()
