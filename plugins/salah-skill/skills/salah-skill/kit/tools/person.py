# مهارة صلاح — © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
"""قصّ الشخص (3.4) — كل موديل في اللي يتقنه:
  1) الحركة: موديل بذاكرة (Robust Video Matting) يمشي على الفيديو كله — الجسم والإيد واللحية، ناعمة زي ما طلعت منه.
  2) الراس: موديل أدقّ (BiRefNet) على الراس، وناخذوا منه الطاقية وأعلى الراس بس (تحتها يحلق خصل اللحية).
  3) «يتحرك مع الراس؟»: قطعة لونها زي الخلفية (شبك الطاقية قدام ستارة) تنعرف من حركتها مش من لونها.
  4) الإيد السريعة: نبنوا صورة الغرفة الفاضية من الفريمات اللي حولها، واللي يختلف عليها ولونه لون بشرته = إيده، حتى لو طلعت لفريم واحد.
usage: person.py <vfr_dir> <out_dir> <mode> <spec>          نفس أوامر u2mask.py بالضبط
  mode=stats : أعلى الراس (y) لكل فريم، بلا ملفات
  mode=cut   : <out_dir>/NNNNN.png شفاف بمقاس الفريم
  spec: '1-300:10' أو '100-220,400-460' (الفريمات من 1، شاملة)
متغيرات: PERSON_DETAIL=0.25 (0.4 لو الشخص بعيد وصغير) · PERSON_EVERY=3 (موديل الراس كل كم فريم والحركة هادية؛ السريعة ياخذها كلها)
         PERSON_FAST=1 (الطبقة 1 بس: معاينة سريعة، أو جهاز ذاكرته أقل من 10GB) · PERSON_HAND=0 (بلا طبقة الإيد)"""
import sys, os, cv2, numpy as np, onnxruntime as ort

HOME = os.path.expanduser(os.environ.get('SALAH_HOME', '~'))
MODEL = HOME + '/models/rvm_resnet50_fp32.onnx'
HEAD = HOME + '/models/birefnet_tiny.onnx'
DETAIL = float(os.environ.get('PERSON_DETAIL', '0.25'))
EVERY = max(1, int(os.environ.get('PERSON_EVERY', '3')))
CHUNK = 48           # فريمات في كل دفعة (الذاكرة)
GAP = 1.6            # اختلاف المفتاحين (بكسل على الحافة) اللي بعده الفريم اللي بينهم ياخذ الموديل بنفسه
WARM = 10            # فريمات تسخين قبل المقطع باش الذاكرة تكون جاهزة من أول فريم
NEAR = (-9, -7, -5, -3, 3, 5, 7, 9)      # الفريمات اللي نقارنوا بيها الحركة


def parse(spec):
    """'a-b:step,…' ← قائمة مقاطع [(a, b, step)]"""
    runs = []
    for part in spec.split(','):
        rng, _, step = part.partition(':')
        a, _, b = rng.partition('-')
        runs.append((int(a), int(b or a), int(step or 1)))
    return runs


def session(path, lean=False):
    so = ort.SessionOptions()
    so.intra_op_num_threads = min(4, os.cpu_count() or 2)
    if lean:                                               # الموديل الثقيل: بلا حجز ذاكرة مسبق
        so.enable_cpu_mem_arena = so.enable_mem_pattern = False
    return ort.InferenceSession(path, so, providers=['CPUExecutionProvider'])


def ram_gb():
    try:
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1e9
    except (ValueError, OSError, AttributeError):
        return 16.


def disk(r):
    r = max(1, int(round(r)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


# ───────── 1) الحركة
class Matter:
    def __init__(self):
        self.net = session(MODEL)
        self.reset()

    def reset(self):
        self.mem = [np.zeros((1, 1, 1, 1), np.float32) for _ in range(4)]

    def __call__(self, bgr, detail=DETAIL):
        x = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255
        feed = {'src': x, 'downsample_ratio': np.array([detail], np.float32)}
        feed.update({f'r{k + 1}i': m for k, m in enumerate(self.mem)})
        fgr, pha, *self.mem = self.net.run(None, feed)
        return fgr[0], pha[0, 0]


def sweep(net, path, ids, lead, got):
    """مرور واحد بالترتيب المعطى، ويخلّي في got الأوضح: {فريم: (لون الشخص، قناع)} بـ8 بت باش الذاكرة ما تكبرش"""
    net.reset(); want = set(ids)
    for i in lead + ids:
        img = cv2.imread(path(i))
        if img is None:
            continue
        f, p = net(img)
        if i not in want:
            continue
        f = (f.transpose(1, 2, 0)[:, :, ::-1].clip(0, 1) * 255).astype(np.uint8); p = (p * 255).round().astype(np.uint8)
        if i in got:
            f0, p0 = got[i]; f = np.where((p0 >= p)[..., None], f0, f); p = np.maximum(p0, p)
        got[i] = f, p


def solid(a):
    """الضباب الخفيف ينشال، وداخل الجسم ما يشفّش أبدًا (إيد مغبّشة، شبك الكاب)"""
    a = np.clip((a.astype(np.float32) / 255 - .08) / .80, 0, 1)
    if a.max() > .5:
        deep = cv2.distanceTransform((a > .12).astype(np.uint8), cv2.DIST_L2, 5) * 1080 / min(a.shape)
        a = np.maximum(a, np.clip((deep - 9) / 12, 0, 1))
    return a


# ───────── 2) الراس
def find_head(a):
    """(أعلى الراس، وسطه، عرضه) — من عمود الجسم، باش إيد مرفوعة فوق الراس ما تغلّطناش"""
    m = a > 127; h, w = m.shape
    rows = np.where(m.any(1))[0]
    if not len(rows):
        return None
    cols = m[(rows[0] + rows[-1]) // 2:].sum(0).astype(np.float32)
    if cols.sum() < 1:
        return None
    cx = int((cols * np.arange(w)).sum() / cols.sum()); half = max(8, w // 10)
    band = np.where(m[:, max(0, cx - half):cx + half].mean(1) > .35)[0]
    if not len(band):
        return None
    top = int(band[0]); wide = []
    for row in m[top + w // 12:top + w // 4:4]:            # عرض القطعة المتصلة بالوسط بس (الإيد جنب الوجه ما تنحسبش)
        gaps = np.where(~row)[0]; l = gaps[gaps < cx]; r = gaps[gaps > cx]
        wide.append((r[0] if len(r) else w) - (l[-1] if len(l) else 0))
    width = float(np.median(wide)) if wide else w * .4
    return top, cx, float(np.clip(width, w * .08, w * .6))


class HeadNet:
    MEAN = np.array([.485, .456, .406], np.float32)
    STD = np.array([.229, .224, .225], np.float32)

    def __init__(self):
        self.net = session(HEAD, lean=True)
        self.inp = self.net.get_inputs()[0].name

    def __call__(self, bgr, head):
        """قناع بمقاس الفريم + وزن: 1 جوّا المربع، وينزل بالتدريج عند حدوده"""
        h, w = bgr.shape[:2]; top, cx, width = head
        n = int(np.clip(width * 3.2, 256, min(h, w)))
        y = int(np.clip(top - n * .11, 0, h - n)); x = int(np.clip(cx - n / 2, 0, w - n))
        t = cv2.resize(bgr[y:y + n, x:x + n], (1024, 1024), interpolation=cv2.INTER_AREA if n > 1024 else cv2.INTER_CUBIC)
        t = ((t[:, :, ::-1].astype(np.float32) / 255 - self.MEAN) / self.STD).transpose(2, 0, 1)[None]
        p = self.net.run(None, {self.inp: t})[0][0, 0]
        if p.min() < -.01 or p.max() > 1.01:
            p = 1 / (1 + np.exp(-p))
        out = np.zeros((h, w), np.float32); out[y:y + n, x:x + n] = cv2.resize(p, (n, n), interpolation=cv2.INTER_CUBIC).clip(0, 1)
        ramp = lambda size, at, full: np.minimum(1 if at <= 0 else np.clip((np.arange(size) - at) / (n * .08), 0, 1),
                                                 1 if at + n >= full else np.clip((at + n - 1 - np.arange(size)) / (n * .08), 0, 1)) * np.ones(size)
        wt = np.outer(ramp(h, y, h), ramp(w, x, w)).astype(np.float32)
        return out, wt


# ───────── 3) يتحرك مع الراس؟
class Motion:
    """يشتغل على نص المقاس. لكل بكسل: حركته أقرب لحركة الراس (+1) ولا لحركة الخلفية (−1)؟"""

    def __init__(self, path):
        self.path = path; self.g = {}; self.c = {}
        self.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)

    def gray(self, i):
        if i not in self.g:
            im = cv2.imread(self.path(i), cv2.IMREAD_GRAYSCALE) if i > 0 and os.path.exists(self.path(i)) else None
            self.g[i] = None if im is None else cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        return self.g[i]

    def forget(self, before):
        for d in (self.g, self.c):
            for i in [i for i in d if i < before]:
                del d[i]

    def zones(self, person, head):
        """(الراس من جوّا، الخلفية) على نص المقاس: وين نلقطوا نقط الحركة"""
        h, w = person.shape[0] // 2, person.shape[1] // 2; u = min(h, w) / 540; top, _, width = [v / 2 for v in head]
        m = cv2.resize(person, (w, h), interpolation=cv2.INTER_AREA)
        inside = cv2.erode((m > 200).astype(np.uint8), disk(4 * u)); inside[int(top + width * 1.3):] = 0
        return inside, cv2.erode((m < 12).astype(np.uint8), disk(12 * u))

    def trail(self, i, mask, reach):
        """نمشوا بالنقط فريم فريم من i لقدّام ولورا (القفزة الكبيرة تضيّعها): {فريم: تحويل من i ليه}"""
        lk = dict(winSize=(25, 25), maxLevel=4); out = {}
        p0 = cv2.goodFeaturesToTrack(self.gray(i), 300, .008, 6, mask=mask)
        if p0 is None or len(p0) < 12:
            return out
        for side in (-1, 1):
            start, p, a = p0, p0, self.gray(i)
            for j in range(i + side, i + side * (reach + 1), side):
                b = self.gray(j)
                if b is None:
                    break
                q, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **lk)
                r, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **lk)
                ok = (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.abs(r - p).reshape(-1, 2).max(1) < 1)
                if ok.sum() < 12:
                    break
                start, p, a = start[ok], q[ok], b
                A, inl = cv2.estimateAffinePartial2D(start.reshape(-1, 2), p.reshape(-1, 2), method=cv2.RANSAC, ransacReprojThreshold=3)
                if A is not None and inl.mean() >= .4:
                    out[j] = A
        return out

    def follow(self, a, b, mask):
        """حركة جزء من الصورة a←b كتحويل واحد (إزاحة ودوران وحجم)، ومعاها نسبة النقط المتفقة"""
        p = cv2.goodFeaturesToTrack(a, 300, .008, 6, mask=mask)
        if p is None or len(p) < 12:
            return None
        lk = dict(winSize=(25, 25), maxLevel=4)
        q, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **lk)
        r, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **lk)
        ok = (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.abs(r - p).reshape(-1, 2).max(1) < 1.5)
        if ok.sum() < 12:
            return None
        A, inl = cv2.estimateAffinePartial2D(p[ok].reshape(-1, 2), q[ok].reshape(-1, 2), method=cv2.RANSAC, ransacReprojThreshold=2.5)
        return None if A is None or inl.mean() < .4 else A

    def color(self, i):
        if i not in self.c:
            im = cv2.imread(self.path(i))
            self.c[i] = None if im is None else cv2.GaussianBlur(cv2.cvtColor(cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB), (0, 0), .8).astype(np.float32)
        return self.c[i]

    def score(self, i, person, head):
        """نرجّعوا الفريمات المجاورة مرة بحركة الراس ومرة بحركة الخلفية، ونشوفوا أي وحدة تطابق كل بكسل"""
        g = self.gray(i); h, w = g.shape; u = min(h, w) / 540; inside, outside = self.zones(person, head)
        num = np.zeros((2, h, w), np.float32); den = num.copy()
        for d in NEAR:
            if self.gray(i + d) is None:
                continue
            A, B = [self.follow(g, self.gray(i + d), z) for z in (inside, outside)]
            if A is None or B is None:
                continue
            miss = []
            for M in (A, B):
                back = cv2.warpAffine(self.color(i + d), M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
                miss.append(cv2.GaussianBlur(np.abs(self.color(i) - back).sum(2).clip(0, 40), (0, 0), 3 * u))
            num[int(d > 0)] += miss[1] - miss[0]; den[int(d > 0)] += miss[0] + miss[1] + 1.5
        if den.max() == 0:
            return None                                    # ما قدرناش نقيسوا الحركة في الفريم هذا
        both = num.sum(0) / np.maximum(den.sum(0), 1e-3)
        if den[0].max() == 0 or den[1].max() == 0:
            return both
        # قطعة من الشخص تطابق في الماضي والمستقبل؛ خلفية انكشفت توا تطابق في اتجاه واحد بس
        return .5 * both + .5 * (num / np.maximum(den, 1e-3)).min(0)

    def missing(self, i, person, alpha, head):
        """(قطع ناقصة من الراس، وين مسموح نزيدوا، وهل الفريم هذا عنده رأي) على نص المقاس: فراغ في محيط الراس (بين الطاقية والودن) يتحرك معاه"""
        s = self.score(i, person, head); hh, hw = person.shape[0] // 2, person.shape[1] // 2; u = min(hh, hw) / 540; top, cx, width = [v / 2 for v in head]
        have = (cv2.resize(alpha, (hw, hh), interpolation=cv2.INTER_AREA) > .5).astype(np.uint8); none = np.zeros_like(have)
        low = min(hh, int(top + width * 1.05))
        blobs, _ = cv2.findContours(have[:low], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not blobs or (s is not None and s.max() <= 0):
            return none, none, True
        room = none.copy(); cv2.fillConvexPoly(room, cv2.convexHull(max(blobs, key=cv2.contourArea)), 1)
        room[int(top + width * .82):] = 0                  # الطاقية فوق الودن؛ تحتها ما نزيدوا شي
        room &= have == 0
        if s is None:                                      # الرأي للجيران بس
            return none, room, False
        room &= s > 0
        add = cv2.morphologyEx(room, cv2.MORPH_OPEN, disk(2 * u))
        n, lab = cv2.connectedComponents(add)
        deep = cv2.distanceTransform(cv2.copyMakeBorder(add, 1, 1, 1, 1, cv2.BORDER_CONSTANT), cv2.DIST_L2, 5)[1:-1, 1:-1]
        for c in range(1, n):
            z = lab == c
            if deep[z].max() > 3.5 * u and s[z].mean() > .08 and self.tucked(z, have, cx, width):   # خيط رفيع = خطأ حركة
                none[z] = 1
        return none, room, True

    @staticmethod
    def tucked(z, have, cx, width):
        """ظهر الطاقية والشعر ورا: اللي تحت الفراغ (الودن) طالع لبرّا أكثر من اللي فوقه.
        تحت حافة الطاقية من قدّام العكس (الحافة طالعة والخد داخل)، وهذاك فراغ حقيقي ما ينسدّش."""
        yy, xx = np.where(z); side = 1 if xx.mean() > cx else -1; e = max(2, int(width * .03))
        def out(a, b):
            c = np.where(have[max(0, a):b].any(0))[0]
            return (c.max() if side > 0 else -c.min()) if len(c) else -9999
        return out(yy.max() - e, yy.max() + int(width * .2)) > out(yy.min() - e, yy.min() + e) + width * .02

    def agree(self, k, near, get, person, head):
        """رأي الفريمات المجاورة في محيط الراس، بعد ما نرجّعوها لمكان راس الفريم k (تحويل واحد: ما يخربش مع السرعة)"""
        inside, _ = self.zones(person, head); h, w = inside.shape; way = self.trail(k, inside, max(abs(q - k) for q in near)) if near else {}
        return [cv2.warpAffine(get(q), way[q], (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) for q in near if q in way]

    def carry(self, alpha, src, dst):
        """ينقل قناع فريم src لمكانه في فريم dst"""
        if src == dst:
            return alpha
        a, b = self.gray(dst), self.gray(src); h, w = alpha.shape
        f = cv2.resize(self.flow.calc(a, b, None), (w, h), interpolation=cv2.INTER_LINEAR)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        return cv2.remap(alpha, xx + f[..., 0] * w / a.shape[1], yy + f[..., 1] * h / a.shape[0], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# ───────── 4) الإيد السريعة
class Room:
    """الغرفة الفاضية: الفريمات المجاورة ترجع لمكان هذا الفريم بحركة الخلفية، وبلا الشخص، وناخذوا الوسيط. على نص المقاس."""
    REACH, STEP, LIFE, LEAST = 45, 4, 12, 5                 # مدى الجيران، كل كم فريم، عمر الصورة، أقل عدد شهود

    def __init__(self, path, net):
        self.path = path; self.net = net; self.img = {}; self.who = {}; self.made = {}

    def frame(self, i):
        if i not in self.img:
            im = cv2.imread(self.path(i)) if i > 0 and os.path.exists(self.path(i)) else None
            self.img[i] = None if im is None else cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        return self.img[i]

    def learn(self, base):
        """أقنعة الفريمات اللي انحسبت أصلًا، وقناع سريع للباقي"""
        for i, a in base.items():
            self.who[i] = cv2.resize(a, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)

    def person(self, i):
        if i not in self.who:
            self.net.reset(); self.net(self.frame(i), .5); self.who[i] = (self.net(self.frame(i), .5)[1] * 255).astype(np.uint8)
        return self.who[i]

    def way(self, i, j):
        """حركة الكاميرا من الفريم i للفريم j من نقط الخلفية بس (None = لقطة ثانية أو مش واضحة)"""
        a, b = [cv2.cvtColor(self.frame(k), cv2.COLOR_BGR2GRAY) for k in (i, j)]; u = min(a.shape) / 540
        p = cv2.goodFeaturesToTrack(a, 500, .004, 8, mask=cv2.erode((self.person(i) < 8).astype(np.uint8), disk(12 * u)))
        if p is None or len(p) < 25:
            return None
        lk = dict(winSize=(31, 31), maxLevel=4)
        q, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **lk); r, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **lk)
        ok = (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.abs(r - p).reshape(-1, 2).max(1) < .7)
        if ok.sum() < 25:
            return None
        H, inl = cv2.findHomography(p[ok], q[ok], cv2.RANSAC, 1.5)
        return H if H is not None and inl.mean() >= .5 else None

    def build(self, k):
        """(الغرفة، قدّاش تتغيّر من فريم لفريم، وين نعرفوها) من مكان الفريم k"""
        h, w = self.frame(k).shape[:2]; u = min(h, w) / 540; pics, free = [], []
        for j in range(k - self.REACH // self.STEP * self.STEP, k + self.REACH + 1, self.STEP):
            H = self.way(k, j) if j == k or self.frame(j) is not None else None
            if H is None:
                continue
            clear = (cv2.dilate(self.person(j), disk(12 * u)) < 20).astype(np.uint8)
            pics.append(cv2.warpPerspective(self.frame(j), H, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP))
            free.append(cv2.warpPerspective(clear, H, (w, h), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) > 0)
        if len(pics) < self.LEAST:
            return None
        free = np.stack(free); n = free.sum(0); mid = np.maximum(n - 1, 0) // 2
        pick = lambda v, bad: np.take_along_axis(np.sort(np.where(free if v.ndim == 3 else free[..., None], v, bad), 0), (mid if v.ndim == 3 else mid[..., None])[None], 0)[0]
        pics = np.stack(pics).astype(np.int16); room = pick(pics, 999).clip(0, 255)
        shake = pick(np.abs(pics - room).max(3), 999)
        return room.astype(np.float32), cv2.GaussianBlur(shake.clip(0, 255).astype(np.float32), (0, 0), 2 * u), (n >= self.LEAST).astype(np.uint8)

    def at(self, i):
        """الغرفة من مكان الفريم i: صورة وحدة تخدم كم فريم، ونحرّكوها مع الكاميرا"""
        near = min(self.made, key=lambda k: abs(k - i), default=None)
        if near is None or abs(near - i) > self.LIFE // 2:
            self.made[i] = self.build(i); near = i
        got = self.made[near]
        if got is None or near == i:
            return got
        H = self.way(i, near)
        if H is None:                                      # قطع بين الاثنين
            self.made[i] = self.build(i); return self.made[i]
        h, w = got[2].shape; f = cv2.WARP_INVERSE_MAP
        return cv2.warpPerspective(got[0], H, (w, h), flags=f | cv2.INTER_LINEAR), cv2.warpPerspective(got[1], H, (w, h), flags=f | cv2.INTER_LINEAR), cv2.warpPerspective(got[2], H, (w, h), flags=f | cv2.INTER_NEAREST)

    def forget(self, before):
        for d, far in ((self.img, self.REACH), (self.who, self.REACH), (self.made, self.LIFE)):
            for i in [i for i in d if i < before - far]:
                del d[i]


def grow(seed, inside, r):
    """يكبّر البذرة جوّا المسموح بس"""
    for _ in range(max(1, int(round(r / 3)))):
        seed = cv2.dilate(seed, disk(3)) & inside
    return seed


def hand(bgr, room, al, head):
    """(قناع الإيد الناعم، وين نعتمدوه بدل القصّ العادي، وين نزيدوه بس) أو None"""
    h, w = al.shape; plate, shake, known = room; hh, hw = known.shape; u = min(hh, hw) / 540; top, cx, width = [v / 2 for v in head]
    small = cv2.resize(bgr, (hw, hh), interpolation=cv2.INTER_AREA); body = cv2.resize(al, (hw, hh), interpolation=cv2.INTER_AREA)
    now = cv2.GaussianBlur(small, (0, 0), .8 * u).astype(np.float32); far = np.linalg.norm(now - plate, axis=2)
    diff = ((far > 22 + 4 * shake) & (known > 0)).astype(np.uint8); diff = cv2.morphologyEx(diff, cv2.MORPH_OPEN, disk(1.5 * u))
    lab = cv2.cvtColor(now.clip(0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
    face = lab[int(top + .8 * width):int(top + 1.05 * width), max(0, int(cx - .25 * width)):int(cx + .25 * width)].reshape(-1, 3)
    if len(face) < 50 or not diff.any():
        return None
    skin = np.median(face[face[:, 0] >= np.percentile(face[:, 0], 40)], 0)
    core = diff & (np.hypot(lab[..., 1] - skin[1], lab[..., 2] - skin[2]) < 13) & (lab[..., 0] > skin[0] * .55) & (far > 40)
    core = cv2.morphologyEx(core.astype(np.uint8), cv2.MORPH_OPEN, disk(2.5 * u))
    yy, xx = np.mgrid[0:hh, 0:hw]; inhead = (np.abs(xx - cx) < .62 * width) & (yy > top - .1 * width) & (yy < top + 1.5 * width)
    n, tag, st, _ = cv2.connectedComponentsWithStats(core); keep = np.zeros_like(core)
    for c in range(1, n):
        z = tag == c; x, y, ww, tt, area = st[c]
        edge = x <= 2 or y <= 2 or x + ww >= hw - 2 or y + tt >= hh - 2       # الإيد داخلة من برّا الكادر، أو لاصقة في الجسم
        if area > 90 * u * u and inhead[z].mean() < .4 and (edge or body[cv2.dilate(z.astype(np.uint8), disk(9 * u)) > 0].max() > .5):
            keep[z] = 1
    if not keep.any():
        return None
    whole = grow(keep, diff, 14 * u)
    # أصابع قدام سقف لونه قريب من البشرة: فرق أضعف يكفي، بشرط جنب الإيد ومش أغمق من الغرفة (الظل أغمق)
    lit = lab[..., 0] - cv2.cvtColor(plate.clip(0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB)[..., 0] > -4
    faint = ((far > 9 + 1.5 * shake) & lit & (known > 0)).astype(np.uint8) | whole
    whole = grow(whole, cv2.morphologyEx(faint, cv2.MORPH_OPEN, disk(2 * u)) | whole, 36 * u)
    whole |= cv2.morphologyEx(cv2.copyMakeBorder(whole, 40, 40, 40, 40, cv2.BORDER_REPLICATE), cv2.MORPH_CLOSE, disk(9 * u))[40:-40, 40:-40] & (known > 0) & ((far > 6) & lit)
    holes, tag, st, _ = cv2.connectedComponentsWithStats(1 - whole)
    for c in range(1, holes):
        if st[c, 4] < 250 * u * u:
            whole[tag == c] = 1
    trunk = cv2.morphologyEx(((body > .5) & (whole == 0)).astype(np.uint8), cv2.MORPH_OPEN, disk(4 * u))
    n, tag, st, _ = cv2.connectedComponentsWithStats(trunk); trunk = (tag == 1 + st[1:, 4].argmax()).astype(np.uint8) if n > 1 else trunk
    whole &= 1 - cv2.dilate(trunk, disk(2 * u))
    # الشفافية: وين البكسل بين لون الغرفة ولون الإيد (الإيد المغبّشة نصها غرفة)
    solid_ = cv2.erode(whole, disk(4 * u)).astype(np.float32); solid_ = solid_ if solid_.any() else whole.astype(np.float32)
    col, seen = np.zeros_like(now), np.zeros((hh, hw), np.float32)
    for s in (4 * u, 12 * u):
        k = cv2.GaussianBlur(solid_, (0, 0), s); t = np.clip(k / .05, 0, 1) * (1 - seen)
        col += cv2.GaussianBlur(now * solid_[..., None], (0, 0), s) / np.maximum(k, 1e-4)[..., None] * t[..., None]; seen += t
    col /= np.maximum(seen, 1e-3)[..., None]; way = col - plate; size = (way ** 2).sum(2)
    a = np.clip((((now - plate) * way).sum(2) / np.maximum(size, 1) - .10) / .75, 0, 1)
    plain = np.clip((cv2.GaussianBlur(whole.astype(np.float32), (0, 0), 2.2 * u) - .2) / .6, 0, 1)      # لون الإيد قريب من الخلفية: الشكل بدل اللون
    sure = np.clip((np.sqrt(size) - 45) / 40, 0, 1) * np.clip(seen, 0, 1); a = a * sure + plain * (1 - sure)
    deep = cv2.distanceTransform(cv2.copyMakeBorder(whole, 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1] / u
    a = np.maximum(a, np.clip((deep - 4) / 5, 0, 1)) * cv2.GaussianBlur(cv2.dilate(whole, disk(4 * u)).astype(np.float32), (0, 0), 1.5 * u)
    clean = known * (1 - cv2.dilate(trunk, disk(9 * u)))
    own = cv2.GaussianBlur((cv2.dilate(whole, disk(45 * u)) & cv2.erode(clean, disk(3 * u))).astype(np.float32), (0, 0), 2 * u)
    up = lambda m: cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)
    return up(a), up(own)


# ───────── التركيب
def blend(base, sharp, wt):
    """جوّا مربع الراس: الموديل الدقيق. ومعاه من الأول أي قطعة سميكة ما شافهاش (إيد بعيدة عن الجسم)"""
    u = min(base.shape) / 1080
    extra = ((base > .6) & (sharp < .4)).astype(np.uint8)
    small = cv2.resize(extra, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    core = cv2.erode(small, disk(6 * u))                   # ~24 بكسل: الإيد تقعد، وشريط الستارة ينشال
    if core.any():
        near = cv2.dilate(core, disk(11 * u)); near = cv2.resize(near.astype(np.float32), base.shape[::-1], interpolation=cv2.INTER_LINEAR)
        sharp = np.maximum(sharp, np.clip((base - .3) / .6, 0, 1) * near.clip(0, 1))
    return sharp * wt + base * (1 - wt)


def paint(bgr, a):
    """لون الحافة = لون الشخص اللي جنبها، مش لون الغرفة. الداخل يقعد بكسلات الفيديو الأصلية"""
    u = min(a.shape) / 1080; img = bgr.astype(np.float32)
    core = cv2.erode((a > .97).astype(np.uint8), disk(2 * u)).astype(np.float32)
    col, seen = np.zeros_like(img), np.zeros_like(a)
    for s in (3 * u, 9 * u):                               # الأقرب أولًا، وبعدها الأوسع للشعر الطويل
        k = cv2.GaussianBlur(core, (0, 0), s); c = cv2.GaussianBlur(img * core[..., None], (0, 0), s) / np.maximum(k, 1e-4)[..., None]
        t = np.clip(k / .05, 0, 1) * (1 - seen); col += c * t[..., None]; seen += t
    w = (np.clip((.97 - a) / .25, 0, 1) * seen)[..., None]
    rgb = img * (1 - w) + (col / np.maximum(seen, 1e-4)[..., None]) * w
    return np.dstack([rgb.clip(0, 255), a * 255]).round().astype(np.uint8)


def natural(bgr, fgr, a):
    """قصّ موديل الحركة زي ما هو: حافة ناعمة بلون الشخص اللي الموديل حسبه، والداخل بكسلات الفيديو الأصلية"""
    w = np.clip((.97 - a) / .12, 0, 1)[..., None]
    return np.dstack([bgr * (1 - w) + fgr.astype(np.float32) * w, a * 255]).clip(0, 255)


def crown(shape, head):
    """وزن الطاقية: 1 من أعلى الراس لتحت حافة الطاقية، وينزل لـ0 قبل ما تبدا اللحية. وعلى الجناب ما يوصلش للإيد"""
    h, w = shape; top, cx, width = head
    y = np.clip((top + .76 * width - np.arange(h, dtype=np.float32)) / (.12 * width), 0, 1)
    x = np.clip((.95 * width - np.abs(np.arange(w, dtype=np.float32) - cx)) / (.15 * width), 0, 1)
    return np.outer(y, x)


def join(low, cap, wt):
    """تركيب قصّين شفافين فوق بعض بوزن، واللون محسوب بالشفافية باش ما يطلعش خط بينهم"""
    a, b = low[..., 3:] * (1 - wt[..., None]), cap[..., 3:] * wt[..., None]; t = a + b
    rgb = np.where(t > 0, (low[..., :3] * a + cap[..., :3] * b) / np.maximum(t, 1e-3), low[..., :3])
    return np.dstack([rgb, t]).clip(0, 255).round().astype(np.uint8)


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
    fine = not os.environ.get('PERSON_FAST')
    if fine and not os.path.exists(HEAD):
        fine = False; print('⚠️ موديل الراس مش محمّل (شغّل setup): قصّ سريع بلا تدقيق', file=sys.stderr)
    if fine and ram_gb() < 9.5:
        fine = False; print(f'⚠️ ذاكرة الجهاز {ram_gb():.0f}GB: قصّ سريع بلا تدقيق (موديل الراس يبّي 10GB)', file=sys.stderr)
    hnet = HeadNet() if fine else None; mo = Motion(path)
    room = Room(path, net) if os.environ.get('PERSON_HAND', '1') != '0' else None
    os.makedirs(out, exist_ok=True)
    for a, b, step in parse(spec):
        ids = have(range(a, b + 1)); keys = sorted(set(ids[::EVERY] + ids[-1:])); raw = {}; done = {}
        base = {}; tint = {}

        def key(k):                                        # فريم مفتاحي: (قناع الراس الدقيق، وزنه، قطع مرشّحة من الحركة، وين مسموح، عنده رأي، الراس)
            if k not in raw:
                head = find_head(base[k])
                if head is None:
                    raw[k] = solid(base[k]), np.zeros(base[k].shape, np.float32), None, None, True, None
                else:
                    p, wt = hnet(cv2.imread(path(k)), head)
                    raw[k] = (p, wt, *mo.missing(k, base[k], p, head), head)
            return raw[k]

        def shape(k):                                      # محيط الراس على نص المقاس: الموديل + القطع المرشّحة
            p, _, add, _, _, _ = key(k)
            m = cv2.resize(p, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
            return m if add is None else np.maximum(m, add.astype(np.float32))

        def between(i, get):                               # قناع فريم من المفتاحين اللي حوله، وقدّاش يختلفوا (بكسل على الحافة)
            lo = max(k for k in keys if k <= i); hi = min(k for k in keys if k >= i)
            if lo == hi:
                return get(i), 0.
            x, y = mo.carry(get(lo), lo, i), mo.carry(get(hi), hi, i); t = (i - lo) / (hi - lo)
            m = (x > .5).astype(np.uint8); edge = int((m - cv2.erode(m, disk(1))).sum()) + 1
            inner = np.minimum(key(lo)[1], key(hi)[1]) > .99     # حدود المربع نفسه ما تنحسبش
            gap = float((np.abs(x - y) * inner).sum() / edge) * 1080 / min(x.shape)
            return np.clip((x * (1 - t) + y * t - .5) * 1.5 + .5, 0, 1).astype(np.float32), gap

        def calm(k):                                       # القطعة تنزاد لو أغلب الجيران متفقين، وتنشال لو فريم واحد بس قالها
            if k in done:
                return done[k]
            p, _, add, room, sees, head = key(k); done[k] = p
            if head is None:
                return p
            near = {min((q for q in keys if q in base and side * (q - k) > 0), key=lambda q: abs(abs(q - k) - 3), default=None) for side in (-1, 1)} - {None}
            votes = mo.agree(k, sorted(near), shape, base[k], head); u = min(p.shape) / 1080
            if not votes:
                return p
            yes = np.mean(votes + [shape(k)] * sees, 0); mine = cv2.resize(p, yes.shape[::-1], interpolation=cv2.INTER_AREA)
            put = cv2.morphologyEx(((yes > .5) & (room > 0)).astype(np.uint8), cv2.MORPH_OPEN, disk(2.5 * u))
            n, lab = cv2.connectedComponents(add)          # قطعة هذا الفريم: تقعد كاملة لو الجيران شافوا أغلبها
            for c in range(1, n):
                z = lab == c
                put[z] = np.mean([(cv2.dilate(v, disk(6 * u))[z] > .5).mean() for v in votes]) >= .5
            n, lab = cv2.connectedComponents(put); mask = (mine > .5).astype(np.uint8)
            for c in range(1, n):
                if not mo.tucked(lab == c, mask, head[1] / 2, head[2] / 2):
                    put[lab == c] = 0
            top, _, width = [v / 2 for v in head]; rvm = cv2.resize(base[k], yes.shape[::-1], interpolation=cv2.INTER_AREA)
            off = ((yes < .4) & (mine > .5) & (rvm < 128)).astype(np.uint8); off[int(top + width):] = 0
            off = cv2.morphologyEx(off, cv2.MORPH_OPEN, disk(2.5 * u)) * (len(votes) > 1) * int(sees)
            if put.any():
                have = (mine > .5).astype(np.uint8)
                whole = cv2.morphologyEx(put | have, cv2.MORPH_CLOSE, disk(5 * u)); whole = cv2.morphologyEx(whole, cv2.MORPH_OPEN, disk(5 * u))
                whole &= cv2.dilate(put, disk(4 * u))
                soft = cv2.GaussianBlur(cv2.resize(whole.astype(np.float32), p.shape[::-1], interpolation=cv2.INTER_LINEAR), (0, 0), 3 * u)
                p = np.maximum(p, np.clip((soft - .3) / .4, 0, 1))
            if off.any():
                p = p * (1 - np.clip(cv2.GaussianBlur(cv2.resize(cv2.dilate(off, disk(3 * u)).astype(np.float32), p.shape[::-1]), (0, 0), 2 * u) * 1.2, 0, 1))
            done[k] = p
            return p

        for c in range(0, len(ids), CHUNK):
            part = ids[c:c + CHUNK]; s, e = part[0], part[-1]
            # مرورين: لقدّام ولورا. الإيد اللي تطلع فجأة يشوفها واحد منهم على الأقل، وناخذوا الأوضح.
            # الذيل: حتى المفتاح اللي بعد آخر فريم في الدفعة
            tail = [i for i in ids if e < i <= e + 3 * EVERY]
            run = part + tail
            before = have(range(s - WARM, s)) or have(range(s + WARM, s, -1))
            after = have(range(run[-1] + WARM, run[-1], -1)) or have(range(run[-1] - WARM, run[-1]))
            got = {}; sweep(net, path, run, before, got); sweep(net, path, run[::-1], after, got)
            base.update({i: got[i][1] for i in run}); tint.update({i: got[i][0] for i in part}); del got
            if room:
                room.learn(base)
            if fine:                                       # حركة سريعة = المفتاحين يختلفوا = الفريم اللي بينهم ياخذ الموديل بنفسه
                spans = [(x, y) for x, y in zip(keys, keys[1:]) if x <= e + EVERY and y >= s and x in base and y in base]
                while spans:
                    x, y = spans.pop(); mid = (x + y) // 2
                    if y - x > 1 and mid in base and between(mid, lambda k: key(k)[0])[1] > GAP:
                        keys.append(mid); keys.sort(); spans += [(x, mid), (mid, y)]
            for i in part:
                if (i - a) % step:
                    continue
                img = cv2.imread(path(i)); al = solid(base[i]); res = natural(img, tint.pop(i), al)
                head = find_head(base[i])
                if fine and head is not None:
                    lo = max(k for k in keys if k <= i); hi = min(k for k in keys if k >= i); t = (i - lo) / max(1, hi - lo)
                    sharp = between(i, calm)[0]; wt = key(lo)[1] * (1 - t) + key(hi)[1] * t
                    al = blend(al, sharp.astype(np.float32), wt)
                    res = join(res, paint(img, al).astype(np.float32), crown(al.shape, head)).astype(np.float32)
                if room and head is not None:
                    plate = room.at(i); arm = hand(img, plate, solid(base[i]), head) if plate else None
                    if arm:
                        new = paint(img, arm[0]).astype(np.float32); res = join(res, new, arm[1]).astype(np.float32)
                        res = np.where(new[..., 3:] > res[..., 3:], new, res)
                cv2.imwrite(f'{out}/{i:05d}.png', res.round().astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 1])
                print(i, flush=True)
            mo.forget(e - 10 - 3 * EVERY)
            if room:
                room.forget(e)
            for d in (base, raw, done):
                for k in [k for k in d if k < e - 3 * EVERY]:
                    del d[k]


if __name__ == '__main__':
    main()
