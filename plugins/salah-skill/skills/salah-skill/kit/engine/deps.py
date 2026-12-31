# مهارة صلاح — فحص الأدوات قبل الشغل: python3 deps.py [--quiet]
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# المحرّك يعتمد على أدوات تتحمّل في كل جلسة (ffmpeg، node، puppeteer، Chromium، مكتبات بايثون، موديلات، خطوط).
# لو وحدة ناقصة أو نسختها قديمة أو التحميل جاب صفحة خطأ بدل الملف، الخطأ يطلع بعدين غامض (فريمات سودا، تفريغ فاضي،
# خط بديل). هذا الفحص يمسكها قبل: يتأكد إن كل أداة موجودة، ونسختها تكفي، والملف المحمّل ملف حقيقي مش صفحة HTML.
#   ✅ تمام · ⚠️ يشتغل بس ناقص ميزة · ❌ وقّف وصلّح (يطلع بالرمز 4، وsetup يعاود التحميل)
# يكتب deps.json جنب WORK لو موجود، وcheck.py يقراه.
import os, re, sys, json, shutil, subprocess, importlib

HOME = os.environ.get('SALAH_HOME', os.path.expanduser('~'))
M, T, FONTS = os.path.join(HOME, 'models'), os.path.join(HOME, 'salah-tools'), os.path.join(HOME, 'fonts')
OK, WARN, FAIL = '✅', '⚠️', '❌'
rows = []
def note(state, name, msg, fix=''): rows.append({'state': state, 'name': name, 'msg': msg, 'fix': fix})

def ver(text):
    m = re.search(r'(\d+)\.(\d+)(?:\.(\d+))?', text or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None
def vs(v): return '.'.join(map(str, v)) if v else '؟'
def out(*cmd):
    try: r = subprocess.run(cmd, capture_output=True, text=True, timeout=20); return (r.stdout + r.stderr).strip()
    except Exception: return ''

def binary(name, need, purpose, flag='-version', fix=''):
    p = shutil.which(name)
    if not p: note(FAIL, name, f'مش موجود — {purpose}', fix); return None
    v = ver(out(p, flag))
    if v and v < need: note(FAIL, name, f'النسخة {vs(v)} قديمة (المحرّك يحتاج {vs(need)} أو أحدث) — {purpose}', fix)
    else: note(OK, name, f'{vs(v)}')
    return v

def real_file(path, min_kb, magic=None):
    """الملف موجود، حجمه معقول، وأوله مش صفحة HTML ولا مؤشّر Git LFS (التحميل الفاشل يجيب واحد منهم)."""
    if not os.path.isfile(path): return 'ناقص'
    kb = os.path.getsize(path) / 1024
    head = open(path, 'rb').read(200)
    if head.lstrip()[:1] == b'<' or b'git-lfs' in head: return 'التحميل جاب صفحة بدل الملف'
    if magic and not any(head.startswith(m) for m in magic): return 'الملف مش بالصيغة المتوقعة'
    if kb < min_kb: return f'صغير برشا ({kb:.0f}KB) — التحميل ما كملش'
    return None

def main():
    quiet = '--quiet' in sys.argv
    redo = 'bash run.sh setup'
    # 1) البرامج
    binary('ffmpeg', (4, 4), 'كل المونتاج والصوت', fix='apt-get install -y ffmpeg')
    binary('ffprobe', (4, 4), 'قياس الملفات والفحص النهائي', fix='apt-get install -y ffmpeg')
    nv = binary('node', (18, 0), 'رسم الفريمات (puppeteer 23 يحتاج node 18+)', flag='--version')
    ff = out('ffmpeg', '-hide_banner', '-filters')
    miss = [f for f in ('loudnorm', 'afftdn', 'freezedetect', 'blackdetect', 'silencedetect', 'acompressor') if f' {f} ' not in ff]
    if ff and miss: note(FAIL, 'فلاتر ffmpeg', 'ناقص: ' + '، '.join(miss) + ' — نسخة ffmpeg مقصوصة', 'apt-get install -y ffmpeg')
    elif ff: note(OK, 'فلاتر ffmpeg', 'كل اللي يحتاجه المحرّك موجود')
    # 2) puppeteer + المتصفح
    pj = os.path.join(T, 'node_modules', 'puppeteer-core', 'package.json')
    if not os.path.isfile(pj): note(FAIL, 'puppeteer', 'مش متنصّب — الرسم ما يشتغلش', redo)
    else:
        pv = ver(json.load(open(pj)).get('version', ''))
        note(OK if pv and pv[0] == 23 else WARN, 'puppeteer', vs(pv) + ('' if pv and pv[0] == 23 else ' — المحرّك متجرّب على 23.x'))
    chrome = os.environ.get('CHROME_PATH') or ''
    if not chrome or not os.path.isfile(chrome): note(FAIL, 'Chromium', 'ما لقيتش المتصفح — حدّد CHROME_PATH لأي Chromium', 'export CHROME_PATH=…')
    else:
        cv = ver(out(chrome, '--version'))
        note(OK if not cv or cv[0] >= 115 else WARN, 'Chromium', vs(cv) + ('' if not cv or cv[0] >= 115 else ' — قديم، الفلاتر والخطوط ممكن تطلع غلط'))
    # 3) مكتبات بايثون
    libs = [('numpy', 'numpy', FAIL, 'كل الأدوات'), ('cv2', 'opencv-python-headless', FAIL, 'القص والوجه والمطابقة'),
            ('PIL', 'pillow', FAIL, 'الصور'), ('scipy', 'scipy', WARN, 'المؤثرات والصوت'), ('soundfile', 'soundfile', FAIL, 'الصوت'),
            ('onnxruntime', 'onnxruntime', FAIL, 'قص الشخص'), ('sherpa_onnx', 'sherpa-onnx', FAIL, 'التفريغ')]
    bad = []
    for mod, pkg, level, why in libs:
        try:
            m = importlib.import_module(mod); v = getattr(m, '__version__', '')
        except Exception as e:
            bad.append(pkg); note(level, mod, f'ما ينفتحش ({type(e).__name__}) — {why}', f'pip install --break-system-packages -U {pkg}'); continue
        if mod == 'numpy' and ver(v) and ver(v) < (1, 22): note(WARN, mod, f'{v} قديمة', f'pip install --break-system-packages -U {pkg}')
    if not bad: note(OK, 'بايثون', 'كل المكتبات تنفتح')
    # 4) الموديلات والخطوط — الملف الحقيقي مش صفحة خطأ
    models = [('silero_vad.onnx', 200, FAIL, 'تقسيم الكلام'), ('u2net_human_seg.onnx', 100000, FAIL, 'قص الشخص'),
              ('face_detection_yunet.onnx', 100, WARN, 'فحص الوجه (يتخطّى بلاه)')]
    for f, kb, level, why in models:
        e = real_file(os.path.join(M, f), kb)
        if e: note(level, f, f'{e} — {why}', f'rm -f {os.path.join(M, f)} && {redo}')
    wd = os.path.join(M, 'sherpa-onnx-whisper-turbo')
    if not os.path.isdir(wd) or not any(n.endswith('.onnx') for n in os.listdir(wd)): note(FAIL, 'whisper', 'موديل التفريغ ناقص', f'rm -rf {wd} && {redo}')
    if not any(r['name'].endswith('.onnx') or r['name'] == 'whisper' for r in rows): note(OK, 'الموديلات', 'كلهم ملفات حقيقية')
    fonts = [f'Tajawal-{w}.ttf' for w in ('Regular', 'Medium', 'Bold', 'ExtraBold', 'Black')] + ['Inter-VF.ttf', 'Cairo-VF.ttf']
    bf = [f for f in fonts if real_file(os.path.join(FONTS, f), 20, magic=(b'\x00\x01\x00\x00', b'OTTO', b'true'))]
    if bf: note(FAIL if any(f.startswith('Tajawal') for f in bf) else WARN, 'الخطوط', 'خربانة أو ناقصة: ' + '، '.join(bf) + ' — الكتابة تطلع بخط بديل', f'rm -f {FONTS}/*.ttf && {redo}')
    else: note(OK, 'الخطوط', f'{len(fonts)} خط سليم')

    fail = sum(r['state'] == FAIL for r in rows); warn = sum(r['state'] == WARN for r in rows)
    if not quiet or fail or warn:
        w = max(len(r['name']) for r in rows)
        print('\n🧰 فحص الأدوات')
        for r in rows:
            if quiet and r['state'] == OK: continue
            print(f"{r['state']}  {r['name'].ljust(w)}  {r['msg']}" + (f"\n    ← {r['fix']}" if r['fix'] and r['state'] != OK else ''))
        print(f'❌ {fail} أداة لازم تتصلّح قبل الشغل' if fail else ('⚠️ يشتغل، بس شوف التنبيهات' if warn else '✅ كل الأدوات جاهزة'))
    work = os.environ.get('WORK')
    if work and os.path.isdir(work):
        json.dump({'fail': fail, 'warn': warn, 'checks': rows}, open(os.path.join(work, 'deps.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sys.exit(4 if fail else 0)

if __name__ == '__main__':
    main()
