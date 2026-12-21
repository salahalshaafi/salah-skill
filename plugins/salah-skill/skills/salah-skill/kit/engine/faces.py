# مهارة صلاح — مكان الوجه في فريمات الفحص: python3 faces.py <work> [خطوة_ثواني]
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
# كُتب من الصفر لمحرّك صلاح (Salah Engine).
#
# يمر على فريمات الفيديو (vfr) كل ربع ثانية، ويلقى الوجه بكاشف YuNet المجاني من OpenCV (يشتغل على الجهاز، بلا نت).
# الفريم اللي ما بان فيه وجه (التفت، يد قدام وجهه) ياخذ أقرب وجه لقيناه لين ثانية قبله أو بعده.
# يكتب faces.json: { step, faces: { رقم_الفريم: [x, y, w, h] نسبة من 0 لـ1 } } — faceguard.js يقراه.
import sys, os, json
import cv2

work = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
STEP = float(sys.argv[2]) if len(sys.argv) > 2 else .25
FPS = 30
caps = json.load(open(os.path.join(work, 'caps.json'), encoding='utf-8'))
total = caps.get('total') or json.load(open(os.path.join(work, 'cut.json')))['total']
vdir = os.path.join(work, 'vfr')
nv = len([f for f in os.listdir(vdir) if f.endswith('.jpg')]) if os.path.isdir(vdir) else 0
if not nv: raise SystemExit('❌ vfr فاضي — شغّل init')

YN = os.path.join(os.path.expanduser(os.environ.get('SALAH_HOME', '~')), 'models', 'face_detection_yunet.onnx')
yn = cv2.FaceDetectorYN.create(YN, '', (320, 320), .7, .3, 20) if os.path.isfile(YN) and hasattr(cv2, 'FaceDetectorYN') else None
hd = getattr(getattr(cv2, 'data', None), 'haarcascades', '')
haar = [c for c in (cv2.CascadeClassifier(hd + n) for n in ('haarcascade_frontalface_alt2.xml', 'haarcascade_frontalface_default.xml')
                    if os.path.isfile(hd + n)) if not c.empty()] if hd else []
if not yn and not haar: raise SystemExit('❌ ما فيش كاشف وجه — شغّل bash run.sh setup (يحمّل face_detection_yunet.onnx)')

def find(path):
    """أكبر وجه في الفريم = المتكلم. YuNet أول (شبكة صغيرة مجانية من OpenCV)، وHaar احتياط."""
    im = cv2.imread(path)
    if im is None: return None
    h, w = im.shape[:2]; k = 480 / w; sw, shh = 480, int(round(h * k))
    sm = cv2.resize(im, (sw, shh))
    if yn:
        yn.setInputSize((sw, shh)); _, r = yn.detect(sm)
        if r is not None and len(r):
            x, y, fw, fh = max(r, key=lambda b: b[2] * b[3])[:4]
            return [float(x) / sw, float(y) / shh, float(fw) / sw, float(fh) / shh]
    g = cv2.equalizeHist(cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY))
    for d in haar:
        r = d.detectMultiScale(g, scaleFactor=1.08, minNeighbors=5, minSize=(48, 48))
        if len(r):
            x, y, fw, fh = max(r, key=lambda b: b[2] * b[3])
            return [x / sw, y / shh, fw / sw, fh / shh]
    return None

frames = sorted({min(nv, max(1, round(i * STEP * FPS) + 1)) for i in range(int(total / STEP) + 1)})
raw = {n: find(os.path.join(vdir, f'{n:05d}.jpg')) for n in frames}
hit = [n for n in frames if raw[n]]
out = {}
for n in frames:
    if raw[n]: out[n] = raw[n]; continue
    near = [m for m in hit if abs(m - n) <= FPS]
    if near: out[n] = raw[min(near, key=lambda m: abs(m - n))]
json.dump({'step': STEP, 'faces': {str(k): [round(x, 4) for x in v] for k, v in out.items()}},
          open(os.path.join(work, 'faces.json'), 'w'))
print(f'🙂 الوجه بان في {len(hit)}/{len(frames)} فريم فحص' + (f' (+{len(out) - len(hit)} من الجيران)' if len(out) > len(hit) else ''))
