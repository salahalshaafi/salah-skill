#!/usr/bin/env python3
"""فحص قاعدة صلاح: المؤثر ما يغطيش على الكلام. python3 sfx_check.py <work>
يقارن sfx.wav بصوت المتكلم (cutz.mp4) كل 20ms، ويفشل لو المؤثر قرب من الصوت وقت الكلام."""
import sys, os, subprocess, numpy as np
W = sys.argv[1] if len(sys.argv) > 1 else '.'
SR = 16000
def rd(p):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', os.path.join(W, p), '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout
    return np.frombuffer(r, dtype=np.float32)
v, s = rd('cutz.mp4'), rd('sfx.wav')
h = SR // 50; n = min(len(v), len(s)) // h
f = lambda x: 10 * np.log10((x[:n * h].reshape(n, h) ** 2).mean(1) + 1e-12)
a, b = f(v), f(s); talk = a > np.percentile(a, 90) - 22; m = (a - b)
bad = np.where(talk & (m < 15) & (b > -60))[0]
print(f'أقل فرق بين الصوت والمؤثر وقت الكلام: {m[talk].min():.1f} dB (المطلوب 15+)')
if len(bad):
    t = sorted({round(i / 50, 1) for i in bad}); print('✗ مؤثر يغطي على كلام عند:', t); sys.exit(1)
print('✓ ما فيش مؤثر يغطي على كلام')
