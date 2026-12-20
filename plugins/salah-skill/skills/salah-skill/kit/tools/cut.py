# مهارة صلاح — © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
# قص الممنتج: يشيل الإعادات (المقاطع اللي تعطيها) ويقصّر السكتات الطويلة، من غير ما ياكل كلمة.
#   python3 cut.py <src.mp4> <out.mp4> ["a-b,c-d"]
#   a-b = مقطع إعادة تشيله (من بداية المحاولة القديمة لبداية المحاولة الأخيرة). كل حد يتظبط لأهدى نقطة صوت قريبة منه.
#   السكتات: أي فترة أهدى من (ذروة الكلام − 26 dB) أطول من MINP ث تتقصّر وتقعد منها ~KEEP ث.
import sys, json, subprocess, os
import numpy as np

src, out = sys.argv[1], sys.argv[2]
ranges = [r for r in (sys.argv[3] if len(sys.argv) > 3 else '').split(',') if r.strip()]
MINP, KEEP, SNAP = float(os.environ.get('MINP', .25)), float(os.environ.get('KEEP', .15)), float(os.environ.get('SNAP', .12))

raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True).stdout
x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
hop = 160  # 10 ms
n = len(x) // hop
db = 20 * np.log10(np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-9)
DUR = len(x) / 16000

def quiet(t):  # أهدى نقطة في ±SNAP
    a, b = max(0, int((t - SNAP) * 100)), min(n, int((t + SNAP) * 100))
    return (a + int(np.argmin(db[a:b]))) / 100

REM = []
for r in ranges:
    a, b = map(float, r.split('-'))
    REM.append((quiet(a), quiet(b)))
USER = list(REM)

thr = np.percentile(db, 90) - 26
q = db < thr
i = 0
edge = int(KEEP * 50)  # نص اللي يقعد من كل سكتة على كل جهة
while i < n:
    if q[i]:
        j = i
        while j < n and q[j]: j += 1
        if (j - i) / 100 >= MINP: REM.append(((i + edge) / 100, (j - edge) / 100))
        i = j
    else:
        i += 1

REM.sort(); M = []
for a, b in REM:
    if M and a <= M[-1][1]: M[-1][1] = max(M[-1][1], b)
    else: M.append([a, b])
M = [m for m in M if m[0] > .05 and m[1] < DUR - .3 and m[1] > m[0]]
keep, t = [], 0.0
for a, b in M:
    if a > t: keep.append([t, a])
    t = b
keep.append([t, DUR])

f, v = [], []
for k, (s, e) in enumerate(keep):
    d = e - s
    f.append(f"[0:v]trim={s:.3f}:{e:.3f},setpts=PTS-STARTPTS[v{k}];[0:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS,"
             f"afade=t=in:d=0.010,afade=t=out:st={max(0, d - .010):.3f}:d=0.010[a{k}]")
    v.append(f"[v{k}][a{k}]")
fc = ';'.join(f) + ';' + ''.join(v) + f"concat=n={len(keep)}:v=1:a=1[v][a]"
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', src, '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-r', '30',
                '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-c:a', 'aac', '-b:a', '256k', out], check=True)

# أماكن الوصل في الملف الجديد: فرّغها من جديد (win.py) وتأكد إن ما فيش كلمة طايحة
joins, acc = [], 0.0
for s, e in keep[:-1]:
    acc += e - s; joins.append(round(acc, 2))
def newt(t):
    return round(sum(min(e, t) - s for s, e in keep if s < t), 2)
retake = [newt(a) for a, _ in USER]
json.dump({'keep': keep, 'removed': M, 'joins': joins, 'retake_joins': retake}, open(os.path.splitext(out)[0] + '_cut.json', 'w'))
print(f'✅ قص: {round(DUR, 2)} ث ← {round(sum(e - s for s, e in keep), 2)} ث · {len(M)} قصة · الوصلات: {joins}')
chk = retake + [j for j in joins if all(abs(j - r) > .5 for r in retake)]
print('افحص الوصلات بالتفريغ (أولها وصلات الإعادات): python3 tools/win.py <audio16k.wav متاع الملف الجديد> ' + ' '.join(f'{max(0, j - 2):.1f}-{j + 2:.1f}' for j in chk[:14]))
