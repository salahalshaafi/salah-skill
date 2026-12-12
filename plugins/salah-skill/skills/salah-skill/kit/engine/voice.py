# مهارة صلاح — نبض الصوت لكل فريم: python3 voice.py <work>
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# يقرا audio16k.wav (من run.sh init) ويكتب voice.json = {"fps": 30, "v": [0..1 لكل فريم]}.
# الطريقة: كل فريم فيديو يتقسم لقطع 10ms، وناخذوا أعلى طاقة فيهم (المقطع اللي انطق فعلًا، مش المتوسط).
# السكوت = قريب من أرضية الغرفة → صفر بالضبط، فالرسم يقف لما المتكلم يسكت وما نخترعوش حركة.
# بعدها نعّومة بسرعتين: يطلع مع الصوت فورًا تقريبًا، وينزل على مهله (الشكل ما يرجفش بين المقاطع).
# المحرّك يقراه تلقائيًا (render.js) ← MV.level(t) و MV.voice(t, {...}).
import sys, os, json
import numpy as np
import soundfile as sf

work = sys.argv[1] if len(sys.argv) > 1 else '.'
FPS = int(sys.argv[2]) if len(sys.argv) > 2 else 30
x, sr = sf.read(os.path.join(work, 'audio16k.wav'), dtype='float32')
if x.ndim > 1: x = x.mean(1)
if not len(x): sys.exit('❌ الصوت فاضي')

SUB = int(sr * .010)                          # قطعة 10ms
per = sr / FPS
nf = int(np.ceil(len(x) / per))
x = np.pad(x, (0, int(nf * per) + SUB - len(x)))
ns = len(x) // SUB
sub = 10 * np.log10((x[:ns * SUB].reshape(ns, SUB).astype(np.float64) ** 2).mean(1) + 1e-10)

db = np.empty(nf)
for i in range(nf):                            # أعلى قطعة داخل الفريم
    a = int(i * per) // SUB; b = max(a + 1, int((i + 1) * per) // SUB)
    db[i] = sub[a:b].max()

floor = np.percentile(db, 12)                  # أرضية الغرفة (السكتات)
voiced = db[db > floor + 8]
top = np.percentile(voiced, 96) if len(voiced) > 10 else db.max()
span = max(6.0, top - (floor + 8))
lin = np.clip((db - (floor + 8)) / span, 0, 1)
lev = lin * lin * (3 - 2 * lin)                # منحنى ناعم: الهمس صغير، والكلام القوي يعبّي

out = np.zeros(nf); y = 0.0
UP, DOWN = .70, .30                            # يطلع بسرعة · ينزل على مهله
for i, v in enumerate(lev):
    y += (v - y) * (UP if v > y else DOWN)
    out[i] = 0.0 if y < .015 else y

json.dump({'fps': FPS, 'v': [round(float(v), 3) for v in out]}, open(os.path.join(work, 'voice.json'), 'w'))
talk = (out > .05).mean() * 100
print(f'🎙️ voice.json · {nf} فريم ({nf / FPS:.1f} ث) · كلام {talk:.0f}% من الوقت · الأرضية {floor:.0f} dB')
