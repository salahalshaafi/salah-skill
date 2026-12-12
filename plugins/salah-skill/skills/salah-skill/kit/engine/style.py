# مهارة صلاح — قياس ستايل ريل مرجعي (Salah Engine 2.3)
# Copyright (c) 2026 Salah Alshaafi. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
#   python3 style.py measure <ملف|رابط> <مجلد>         ← إيقاع التقطيع + ألوانه + تزامنه مع الصوت، ولوحات وملاحظات
#   python3 style.py try <مجلد الستايل> <مجلد الشغل> <ثانية>  ← قبل/بعد: الأصل يسار، تصوير صلاح بألوانه يمين
#
# الأرقام تجاوب «كم وكيف يقطع، وشن ألوانه». الخط والكروت والمعالجات تتشاف بالعين من اللوحات وتنكتب في المسودة.
# المحفوظ وصف وأرقام، مش نسخة من فيديو حد: لا لقطاته ولا شعاره ولا كلامه يدخلوا في فيديو صلاح.
import sys, os, json, math, shutil, subprocess, tempfile
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

BASE = os.environ.get('SALAH_HOME', os.path.expanduser('~'))


def font(size):
    for p in (os.path.join(BASE, 'fonts', 'Inter-VF.ttf'), '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def hexc(rgb):
    return '#%02X%02X%02X' % tuple(int(round(max(0, min(255, v)))) for v in rgb)


def fetch(src, out):
    """ملف محلي يرجع زي ما هو. الرابط: نجرّبوا yt-dlp مرة وحدة، ولو فشل نوقفوا ونقولوا."""
    if not src.startswith(('http://', 'https://')):
        if not os.path.exists(src):
            sys.exit(f'❌ الملف {src} مش موجود')
        return os.path.abspath(src)
    dst = os.path.join(out, 'ref.mp4')
    cmd = [sys.executable, '-m', 'yt_dlp', '-q', '--no-playlist', '-f', 'mp4/bestvideo*+bestaudio/best', '--merge-output-format', 'mp4', '-o', dst, src]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        ok = r.returncode == 0 and os.path.exists(dst)
    except Exception as e:
        ok, r = False, type('r', (), {'stderr': str(e)})
    if not ok:
        sys.exit('❌ ما قدرتش ننزّل الرابط (غالبًا الموقع محجوب في مساحة العمل).\n'
                 '   نزّله بـApify (dz_omar/universal-downloader) أو خلّي صلاح يبعث الملف، وبعدها:\n'
                 f'   bash run.sh style <الملف> <اسم>\n   {(r.stderr or "").strip()[-300:]}')
    return dst


def soft_hist(hsv):
    """هستوقرام لكل قناة، منعّم على الخانات المجاورة: لون سادة يتبدّل شوية (ذوبان) ما يحسبش قصّة."""
    out = []
    for ch, bins, rng, wrap in ((0, 18, 180, True), (1, 8, 256, False), (2, 8, 256, False)):
        h = cv2.calcHist([hsv], [ch], None, [bins], [0, rng]).flatten()
        k = np.array([.2, .6, .2])
        h = np.convolve(np.concatenate([h[-1:], h, h[:1]]) if wrap else np.pad(h, 1, mode='edge'), k, mode='valid')
        out.append(h / max(1e-9, h.sum()) / 3)
    return np.concatenate(out).astype(np.float32)


def scan(path):
    """فريم فريم: بصمة صغيرة لكل فريم (رمادي مصغّر + هستوقرام ألوان + إضاءة)."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    sw = 90; sh = max(2, round(sw * H / max(1, W)))
    grays, hists, lum, sat = [], [], [], []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        sm = cv2.resize(fr, (sw, sh), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)
        hists.append(soft_hist(hsv))
        g = cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        grays.append(g); lum.append(float(g.mean())); sat.append(float(hsv[..., 1].mean() / 255))
    cap.release()
    return fps, W, H, grays, hists, np.array(lum), np.array(sat)


def changes(grays, hists):
    """لكل فريم: قد ايش اختلف عن سابقه — خليط من توزيع الألوان (Bhattacharyya) وفرق البكسلات."""
    s = np.zeros(len(grays), np.float32); px = np.zeros(len(grays), np.float32)
    for i in range(1, len(grays)):
        dh = cv2.compareHist(hists[i - 1], hists[i], cv2.HISTCMP_BHATTACHARYYA)
        dp = float(np.abs(grays[i] - grays[i - 1]).mean())
        s[i] = .55 * dh + .45 * min(1, dp * 2.2); px[i] = dp
    return s, px


def find_cuts(s, lum, fps):
    """حاد = قفزة في فريم واحد وجيرانه هاديين · ومضة = الإضاءة تطلع وترجع بسرعة · ناعم = تغيّر متواصل على عدة فريمات."""
    n = len(s); hard, flashes, soft = [], [], []
    gap = max(3, int(fps * .12))
    for i in range(1, n - 1):
        lo, hi = max(1, i - 15), min(n, i + 16)
        around = np.concatenate([s[lo:i], s[i + 1:hi]])
        base = float(np.median(around)) if around.size else 0
        side = max(s[i - 1], s[i + 1])
        busy = int((s[max(0, i - 3):i + 4] > .15).sum())   # في الذوبان 4 فريمات أو أكثر حواليه كلها تتحرك
        if s[i] > max(.2, base * 3.5 + .08) and s[i] > side * 2.2 + .04 and busy < 4:
            if hard and i - hard[-1] < gap:
                if s[i] > s[hard[-1]]:
                    hard[-1] = i
                continue
            hard.append(i)
    if n > 1 and s[-1] > .2 and s[-1] > s[-2] * 2.2 + .04:
        hard.append(n - 1)
    for i in range(4, n - 1):                            # أول 4 فريمات: بداية الفيديو مش ومضة
        if lum[i] - lum[i - 1] > .22:
            back = next((j for j in range(i + 1, min(n, i + 7)) if lum[j] < lum[i] - .18), None)
            if back and (not flashes or i - flashes[-1] > 8):
                flashes.append(i)
    hard = [c for c in hard if c >= fps * .15 and not any(f - 1 <= c <= f + 7 for f in flashes)]   # أول 0.15 ث: بداية الملف مش قصّة
    # ناعم: 3 فريمات أو أكثر ورا بعض كلها تتغيّر، والمجموع كبير، وما فيهاش قصّة حادّة
    i = 1
    while i < n:
        if s[i] > .06:
            j = i
            while j + 1 < n and s[j + 1] > .06:
                j += 1
            seg = s[i:j + 1]
            if j - i + 1 >= 3 and seg.sum() > .7 and not any(i - 2 <= c <= j + 2 for c in hard + flashes):
                soft.append((i + j) // 2)
            i = j + 1
        else:
            i += 1
    return hard, flashes, soft


def onsets(path, fps_v):
    """ضربات الصوت (بداية كل صوت قوي): فرق الطيف بين نوافذ 10 ملي ث."""
    tmp = tempfile.mktemp(suffix='.wav')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', '16000', '-y', tmp], capture_output=True)
    if r.returncode or not os.path.exists(tmp):
        return None
    import soundfile as sf
    a, sr = sf.read(tmp); os.remove(tmp)
    if a.size < sr * .5:
        return None
    hop, win = 160, 1024
    frames = 1 + (len(a) - win) // hop
    if frames < 10:
        return None
    idx = np.arange(win)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(a[idx] * np.hanning(win), axis=1))
    flux = np.maximum(0, np.diff(np.log1p(spec * 50), axis=0)).sum(1)
    flux = (flux - np.median(flux)) / (flux.std() + 1e-9)
    peaks, last = [], -1e9
    for i in range(1, len(flux) - 1):
        if flux[i] > 1.8 and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and i - last > 10:
            peaks.append((i + 1) * hop / sr); last = i
    return peaks


def palette(path, n_frames, k=7):
    cap = cv2.VideoCapture(path); pts = []
    for f in np.linspace(0, max(0, n_frames - 1), min(60, n_frames)).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f)); ok, fr = cap.read()
        if ok:
            pts.append(cv2.resize(fr, (72, 128), interpolation=cv2.INTER_AREA).reshape(-1, 3))
    cap.release()
    px = np.concatenate(pts).astype(np.float32)
    lab = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, .5)
    cv2.setRNGSeed(7)
    _, lab_id, centers = cv2.kmeans(lab, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(lab_id.flatten(), minlength=k) / len(lab_id)
    rgb = cv2.cvtColor(centers.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    out = []
    for i in np.argsort(-share):
        L, A, B = centers[i]; chroma = math.hypot(A - 128, B - 128)
        out.append({'hex': hexc(rgb[i]), 'share': round(float(share[i]), 3), 'L': round(float(L) / 2.55), 'chroma': round(chroma)})
    acc = max((c for c in out if c['share'] > .015 and c['chroma'] > 22), key=lambda c: c['chroma'] * math.sqrt(c['share']), default=None)
    big = [c for c in out if c['share'] > .03] or out
    Lall = lab[:, 0] / 2.55
    return {
        'colors': out,
        'accent': acc['hex'] if acc else None,
        'dark': min(big, key=lambda c: c['L'] + c['chroma'] * .4)['hex'],     # غامق وأقرب للحياد (للحبر والكروت الغامقة)
        'light': max(big, key=lambda c: c['L'] - c['chroma'] * .6)['hex'],    # فاتح وأقرب للحياد (لكرت الكابشن)
        'brightness': round(float(Lall.mean())), 'contrast': round(float(Lall.std())),
        'warmth': round(float((lab[:, 2] - 128).mean()), 1),
    }


def text_bands(path, n_frames, bands=24):
    """وين الكلام المكتوب غالبًا: النص يعطي حواف كثيفة في نفس الشريط عبر فريمات كثيرة (تقدير، مش قراءة)."""
    cap = cv2.VideoCapture(path); dens = []
    for f in np.linspace(0, max(0, n_frames - 1), min(40, n_frames)).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f)); ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(fr, (270, 480), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        e = cv2.Canny(g, 120, 240) > 0
        dens.append([e[int(b * 480 / bands):int((b + 1) * 480 / bands)].mean() for b in range(bands)])
    cap.release()
    if not dens:
        return []
    d = np.median(np.array(dens), 0); base = np.median(d) + 1e-6
    top = [int(b) for b in np.argsort(-d)[:3] if d[b] > base * 1.6]
    return sorted([{'y_from': round(b / bands * 100), 'y_to': round((b + 1) / bands * 100), 'x_median': round(float(d[b] / base), 1)} for b in top], key=lambda r: r['y_from'])


def grab(path, f, w):
    cap = cv2.VideoCapture(path); cap.set(cv2.CAP_PROP_POS_FRAMES, int(f)); ok, fr = cap.read(); cap.release()
    if not ok:
        return None
    im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    return im.resize((w, round(w * im.height / im.width)), Image.LANCZOS)


def sheets(path, out, shots, fps, n):
    """لوحة شبكية: صورة من منتصف كل لقطة. ولو اللقطات أقل من 8، صورة كل ثانية ونص."""
    picks = [(int((a + b) / 2), i + 1) for i, (a, b) in enumerate(shots)]
    if len(picks) < 8:
        picks = [(int(f), None) for f in np.arange(fps * .5, n, fps * 1.5)]
    picks = picks[:36]
    TW, cols, lab = 216, 6, 30
    th = None; tiles = []
    for f, sid in picks:
        im = grab(path, f, TW)
        if im:
            th = th or im.height; tiles.append((im, f, sid))
    if not tiles:
        return []
    rows = math.ceil(len(tiles) / cols); G = 8
    sheet = Image.new('RGB', (cols * (TW + G) + G, rows * (th + lab + G) + G), (22, 22, 26)); d = ImageDraw.Draw(sheet); fn = font(18)
    for k, (im, f, sid) in enumerate(tiles):
        r, c = divmod(k, cols); x, y = G + c * (TW + G), G + r * (th + lab + G)
        sheet.paste(im, (x, y))
        d.text((x + TW // 2, y + th + lab // 2), f'{f / fps:.2f}s' + (f'  #{sid}' if sid else ''), fill=(235, 235, 235), font=fn, anchor='mm')
    p = os.path.join(out, 'sheet.jpg'); sheet.save(p, quality=86)
    # فريمات كبيرة: نص أطول 3 لقطات (غالبًا فيها المعالجة الأساسية)
    longest = sorted(shots, key=lambda s: s[0] - s[1])[:3]
    det = []
    for i, (a, b) in enumerate(sorted(longest)):
        im = grab(path, int((a + b) / 2), 540)
        if im:
            q = os.path.join(out, f'close-{i + 1}.jpg'); im.save(q, quality=90); det.append(q)
    return [p] + det


def strip(pal, out):
    cols = pal['colors']; w, h = 1080, 220
    im = Image.new('RGB', (w, h), (20, 20, 24)); d = ImageDraw.Draw(im); fn = font(22); x = 0
    for c in cols:
        cw = max(60, round(w * c['share'])) if c is not cols[-1] else w - x
        d.rectangle([x, 0, x + cw, 160], fill=c['hex'])
        d.text((x + cw // 2, 190), c['hex'] + (' ★' if c['hex'] == pal['accent'] else ''), fill=(230, 230, 230), font=fn, anchor='mm')
        x += cw
        if x >= w:
            break
    p = os.path.join(out, 'palette.png'); im.save(p); return p


def measure(src, out):
    os.makedirs(out, exist_ok=True)
    path = fetch(src, out)
    fps, W, H, grays, hists, lum, sat = scan(path)
    n = len(grays)
    if n < fps:
        sys.exit('❌ الفيديو أقصر من ثانية أو ما انقراش')
    dur = n / fps
    s, px = changes(grays, hists)
    hard, flashes, soft = find_cuts(s, lum, fps)
    bounds = sorted(set([0] + hard + flashes + [n]))
    shots = [(bounds[k], bounds[k + 1]) for k in range(len(bounds) - 1) if bounds[k + 1] > bounds[k]]
    lens = np.array([(e - b0) / fps for b0, e in shots])
    inside = [float(px[a + 1:b].mean()) for a, b in shots if b - a > 2]
    motion = float(np.median(inside)) if inside else 0
    ons = onsets(path, fps)
    sync = None
    if ons and hard:
        tol = .07
        hit = sum(1 for c in hard if any(abs(c / fps - o) <= tol for o in ons))
        chance = min(1, len(ons) / dur * tol * 2)
        sync = {'onsets': len(ons), 'cuts_on_sound': hit, 'share': round(hit / len(hard), 2), 'chance': round(chance, 2)}
    pal = palette(path, n)
    rep = {
        'source': src if src.startswith('http') else os.path.basename(src),
        'video': {'w': W, 'h': H, 'fps': round(fps, 2), 'seconds': round(dur, 2), 'frames': n},
        'cuts': {
            'hard': [round(c / fps, 2) for c in hard], 'flash': [round(c / fps, 2) for c in flashes], 'soft': [round(c / fps, 2) for c in soft],
            'shots': len(shots), 'avg_shot': round(float(lens.mean()), 2), 'median_shot': round(float(np.median(lens)), 2),
            'shortest': round(float(lens.min()), 2), 'longest': round(float(lens.max()), 2),
            'regularity': round(float(lens.std() / max(1e-6, lens.mean())), 2),
            'hook_cuts_3s': sum(1 for c in hard + flashes if c / fps < 3),
            'per_5s': [sum(1 for c in hard + flashes if k <= c / fps < k + 5) for k in range(0, math.ceil(dur), 5)],
        },
        'motion_in_shot': round(motion, 4), 'motion_label': 'ثابت' if motion < .012 else 'حركة خفيفة' if motion < .03 else 'حركة كثيرة',
        'sound_sync': sync,
        'palette': pal,
        'text_bands_estimate': text_bands(path, n),
        'saturation': round(float(sat.mean()), 2),
    }
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), ensure_ascii=False, indent=1)
    files = sheets(path, out, shots, fps, n) + [strip(pal, out)]
    write_notes(rep, out)
    c = rep['cuts']
    print(f'📏 {rep["video"]["seconds"]} ث · {c["shots"]} لقطة · متوسط اللقطة {c["avg_shot"]} ث (الوسيط {c["median_shot"]}) · قصّات الهوك في أول 3 ث: {c["hook_cuts_3s"]}')
    print(f'   حاد: {c["hard"]}')
    if c['flash']: print(f'   ومضات: {c["flash"]}')
    if c['soft']: print(f'   ناعم (تقدير): {c["soft"]}')
    print(f'   الانتظام: {c["regularity"]} (صفر = كل اللقطات نفس الطول) · داخل اللقطة: {rep["motion_label"]}')
    if sync: print(f'   القص على الصوت: {sync["cuts_on_sound"]}/{len(hard)} ({int(sync["share"] * 100)}٪، الصدفة ≈{int(sync["chance"] * 100)}٪)')
    print(f'🎨 التمييز {pal["accent"]} · الغامق {pal["dark"]} · الفاتح {pal["light"]} · الإضاءة {pal["brightness"]}/100 · التباين {pal["contrast"]} · {"دافي" if pal["warmth"] > 4 else "بارد" if pal["warmth"] < -4 else "محايد"}')
    if rep['text_bands_estimate']: print('🔤 الكلام المكتوب غالبًا بين: ' + ' · '.join(f'{b["y_from"]}–{b["y_to"]}٪' for b in rep['text_bands_estimate']) + ' من فوق (تقدير)')
    print('📁 ' + '\n   '.join(files + [os.path.join(out, 'report.json'), os.path.join(out, 'notes.md')]))
    print('👀 الخطوة الجاية: افتح sheet.jpg وclose-*.jpg بعينك، وكمّل الخانات اللي عليها «👀» في notes.md')


def write_notes(r, out):
    c, p, v = r['cuts'], r['palette'], r['video']
    sync = r['sound_sync']
    L = [
        f'# أسلوب «👀 الاسم» — مرجع: 👀 الحساب (قياس آلي {r["source"]})', '',
        '**الحالة:** قياس آلي بأداة style في Salah Engine. الأرقام مقاسة، والخانات اللي عليها 👀 تتكمّل بالعين من اللوحات.', '',
        '## القياس', '| القياس | القيمة |', '|---|---|',
        f'| الملف | {v["w"]}×{v["h"]}، {v["fps"]} فريم/ث، {v["seconds"]} ث |',
        f'| عدد اللقطات | {c["shots"]} |',
        f'| متوسط اللقطة | {c["avg_shot"]} ث (الوسيط {c["median_shot"]}، الأقصر {c["shortest"]}، الأطول {c["longest"]}) |',
        f'| قصّات الهوك (أول 3 ث) | {c["hook_cuts_3s"]} |',
        f'| الانتظام | {c["regularity"]} (أقل من 0.4 = إيقاع ثابت، أكثر من 0.8 = متقلّب) |',
        f'| القصّات كل 5 ث | {" · ".join(map(str, c["per_5s"]))} |',
        f'| داخل اللقطة | {r["motion_label"]} |',
    ]
    if sync:
        L.append(f'| القص على ضربة صوت | {sync["cuts_on_sound"]} من {len(c["hard"])} ({int(sync["share"] * 100)}٪، الصدفة ≈{int(sync["chance"] * 100)}٪) |')
    L += ['', f'**القطع الحاد (بالثانية):** {"، ".join(map(str, c["hard"])) or "ما فيش"}.']
    if c['flash']: L.append(f'**ومضات:** {"، ".join(map(str, c["flash"]))}.')
    if c['soft']: L.append(f'**تبديلات ناعمة (تقدير):** {"، ".join(map(str, c["soft"]))}.')
    L += ['', '## الألوان', '| الدور | اللون |', '|---|---|',
          f'| التمييز | {p["accent"] or "ما فيش لون مشبّع واضح"} |', f'| الغامق | {p["dark"]} |', f'| الفاتح | {p["light"]} |',
          f'| الإضاءة / التباين | {p["brightness"]}/100 · {p["contrast"]} |',
          '', 'كل الألوان بنسبتها: ' + ' · '.join(f'{x["hex"]} {int(x["share"] * 100)}٪' for x in p['colors'])]
    if r['text_bands_estimate']:
        L += ['', '**مكان الكلام المكتوب (تقدير من الحواف):** ' + ' · '.join(f'{b["y_from"]}–{b["y_to"]}٪ من فوق' for b in r['text_bands_estimate'])]
    L += ['', '## بالعين 👀 (من sheet.jpg وclose-*.jpg)',
          '- **الخط:** 👀 (عريض/مائل/serif، وأقرب بديل عربي)',
          '- **الكابشن:** 👀 (وين، كم كلمة، صندوق؟، الكلمة المهمة كيف تتميّز)',
          '- **الشخص:** 👀 (مقصوص؟ ورا الكلام؟ داخل كرت؟)',
          '- **الكروت والأشكال:** 👀', '- **الانتقالات:** 👀 (لكل قصّة فوق: شن صار)',
          '- **المعالجات المميزة:** 👀 (جدول: الوقت · المعالجة · الوصف)',
          '', '## شن يتنفذ عند صلاح', '| المستوى | المعالجات |', '|---|---|',
          '| ✅ بمحرّكنا | 👀 |', '| ⚠️ تقريبي | 👀 |', '| ⛔ يحتاج تصوير أو أداة | 👀 |',
          '', '## الفرق عن الأصل (لازم صلاح يعرفه)', '- لقطة وحدة من السيارة ما تعطيش نفس تنوّع اللقطات: الإيقاع يجي من الموشن والزوم بدل القص. 👀',
          '', '> وصف وأرقام بس: لا لقطات الأصل، ولا شعاره، ولا كلامه يدخلوا في فيديو صلاح.']
    open(os.path.join(out, 'notes.md'), 'w').write('\n'.join(L) + '\n')


def try_style(sdir, work, sec):
    """قبل/بعد: نلبّسوا ألوان الستايل لثيم فيديو صلاح مؤقتًا، ونرسموا الفريم، ونرجّعوا الثيم زي ما كان."""
    rep = json.load(open(os.path.join(sdir, 'report.json'))); pal = rep['palette']
    th_p = os.path.join(work, 'theme.json'); keep = open(th_p).read(); th = json.loads(keep)
    acc = pal['accent'] or th.get('acc'); dark = pal['dark']; light = pal['light']
    th.update({'acc': acc, 'mustard': acc, 'ink': dark, 'tealDeep': dark, 'cream': light, 'bg': light})
    eng = os.path.dirname(os.path.abspath(__file__))
    try:
        open(th_p, 'w').write(json.dumps(th, ensure_ascii=False, indent=1))
        shutil.copy(os.path.join(eng, 'engine.js'), work)
        subprocess.run(['node', os.path.join(eng, 'render.js'), work, 'preview', str(sec)], check=True)
    finally:
        open(th_p, 'w').write(keep)
    mine = Image.open(os.path.join(work, 'preview', f'{float(sec):.2f}.jpg')).convert('RGB')
    det = sorted(f for f in os.listdir(sdir) if f.startswith('close-'))
    ref = Image.open(os.path.join(sdir, det[0])).convert('RGB') if det else Image.new('RGB', (540, 960), (30, 30, 30))
    h = 960; a = ref.resize((round(ref.width * h / ref.height), h)); b = mine.resize((540, h))
    G = 16; im = Image.new('RGB', (a.width + b.width + G * 3, h + 70), (22, 22, 26)); d = ImageDraw.Draw(im); fn = font(26)
    im.paste(a, (G, 54)); im.paste(b, (a.width + G * 2, 54))
    d.text((G + a.width // 2, 28), 'reference', fill=(230, 230, 230), font=fn, anchor='mm')
    d.text((a.width + G * 2 + 270, 28), 'Salah + palette', fill=(230, 230, 230), font=fn, anchor='mm')
    p = os.path.join(sdir, f'before-after-{float(sec):.2f}.jpg'); im.save(p, quality=88); print('🪞 ' + p)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == 'measure':
        measure(a[1], a[2])
    elif len(a) >= 4 and a[0] == 'try':
        try_style(a[1], a[2], a[3])
    else:
        print(__doc__ or open(__file__).read().split('import')[0])
