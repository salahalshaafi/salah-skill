# مهارة صلاح — © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
"""قصّ الشخص بذاكرة بين الفريمات (3.0) — الراس والشعر والإيد المتحركة، بلا قطع من الخلفية.
الموديل (Robust Video Matting) يتذكّر الفريمات اللي فاتت، فالحافة ما ترجفش والإيد السريعة ما تطيرش.
usage: person.py <vfr_dir> <out_dir> <mode> <spec>          نفس أوامر u2mask.py بالضبط
  mode=stats : أعلى الراس (y) لكل فريم، بلا ملفات
  mode=cut   : <out_dir>/NNNNN.png شفاف بمقاس الفريم
  spec: '1-300:10' أو '100-220,400-460' (الفريمات من 1، شاملة)
متغيرات: PERSON_DETAIL=0.25 (الافتراضي للّي وجهه قريب؛ 0.4 لو الشخص بعيد وصغير في الكادر)"""
import sys, os, cv2, numpy as np, onnxruntime as ort

HOME = os.path.expanduser(os.environ.get('SALAH_HOME', '~'))
MODEL = HOME + '/models/rvm_resnet50_fp32.onnx'
DETAIL = float(os.environ.get('PERSON_DETAIL', '0.25'))
CHUNK = 48           # فريمات في كل دفعة (الذاكرة)
WARM = 10            # فريمات تسخين قبل المقطع باش الذاكرة تكون جاهزة من أول فريم


def parse(spec):
    """'a-b:step,…' ← قائمة مقاطع [(a, b, step)]"""
    runs = []
    for part in spec.split(','):
        rng, _, step = part.partition(':')
        a, _, b = rng.partition('-')
        runs.append((int(a), int(b or a), int(step or 1)))
    return runs


class Matter:
    def __init__(self):
        so = ort.SessionOptions()
        so.intra_op_num_threads = min(4, os.cpu_count() or 2)
        self.net = ort.InferenceSession(MODEL, so, providers=['CPUExecutionProvider'])
        self.reset()

    def reset(self):
        self.mem = [np.zeros((1, 1, 1, 1), np.float32) for _ in range(4)]

    def __call__(self, bgr):
        x = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255
        feed = {'src': x, 'downsample_ratio': np.array([DETAIL], np.float32)}
        feed.update({f'r{k + 1}i': m for k, m in enumerate(self.mem)})
        fgr, pha, *self.mem = self.net.run(None, feed)
        return fgr[0].transpose(1, 2, 0)[:, :, ::-1] * 255, pha[0, 0]


def finish(bgr, fgr, a):
    """الضباب الخفيف ينشال · داخل الجسم ما يشفّش أبدًا · لون الحافة لون الشخص مش لون الغرفة"""
    a = np.clip((a - .08) / .80, 0, 1)
    if a.max() > .5:                                       # العمق داخل الشخص: بعيد عن الخلفية = صلب (إيد مغبّشة، شبك الكاب)
        deep = cv2.distanceTransform((a > .12).astype(np.uint8), cv2.DIST_L2, 5) * 1080 / a.shape[1]
        a = np.maximum(a, np.clip((deep - 9) / 12, 0, 1))
    w = np.clip((.97 - a) / .12, 0, 1)[..., None]          # الحافة بس؛ الداخل يقعد بكسلات الفيديو الأصلية
    rgb = bgr * (1 - w) + fgr * w
    return np.dstack([rgb.clip(0, 255), a * 255]).round().astype(np.uint8)


def sweep(net, path, ids, lead):
    """مرور واحد بالترتيب المعطى: {فريم: (لون، قناع)} بـ8 بت باش الذاكرة ما تكبرش"""
    net.reset(); got = {}
    for i in lead + ids:
        img = cv2.imread(path(i))
        if img is None:
            continue
        f, p = net(img)
        if i in ids:
            got[i] = f.clip(0, 255).astype(np.uint8), (p * 255).round().astype(np.uint8)
    return got


def main():
    vfr, out, mode, spec = sys.argv[1:5]
    path = lambda i: f'{vfr}/{i:05d}.jpg'
    have = lambda ids: [i for i in ids if i >= 1 and os.path.exists(path(i))]
    net = Matter()
    if mode == 'stats':                                    # فريمات متباعدة: كل واحد لحاله
        for a, b, step in parse(spec):
            for i in have(range(a, b + 1, step)):
                net.reset(); img = cv2.imread(path(i)); net(img)
                rows = np.where((net(img)[1] > .5).sum(1) > 40)[0]
                print(i, int(rows[0]) if len(rows) else -1, flush=True)
        return
    os.makedirs(out, exist_ok=True)
    for a, b, step in parse(spec):
        ids = have(range(a, b + 1))
        for k in range(0, len(ids), CHUNK):
            part = ids[k:k + CHUNK]; s, e = part[0], part[-1]
            # مرورين: لقدّام ولورا. الإيد اللي تطلع فجأة يشوفها واحد منهم على الأقل، وناخذوا الأوضح
            before = have(range(s - WARM, s)) or have(range(s + WARM, s, -1))
            after = have(range(e + WARM, e, -1)) or have(range(e - WARM, e))
            fw = sweep(net, path, part, before)
            bw = sweep(net, path, part[::-1], after)
            for i in part:
                if (i - a) % step:
                    continue
                (f1, p1), (f2, p2) = fw[i], bw[i]
                fgr = np.where((p1 >= p2)[..., None], f1, f2).astype(np.float32)
                img = cv2.imread(path(i)).astype(np.float32)
                cv2.imwrite(f'{out}/{i:05d}.png', finish(img, fgr, np.maximum(p1, p2) / 255.), [cv2.IMWRITE_PNG_COMPRESSION, 1])
                print(i, flush=True)


if __name__ == '__main__':
    main()
