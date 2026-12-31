#!/bin/bash
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
# مهارة صلاح — خطوات المونتاج (بيئة سحابية لينكس). كل خطوة تنشغل لحالها:
#   bash run.sh setup              ← أدوات + موديلات + خطوط (مرة بالجلسة)
#   bash run.sh init <video.mp4>   ← مجلد شغل + فريمات + صوت
#   bash run.sh takes [list|cut N|back N|breath [ث|off|on]|off]  ← قص الممنتج الآلي: الإعادات (آخر محاولة) + السكتات، وتفريغ الوصلات
#   bash run.sh cut <خام.mp4> <نظيف.mp4> ["a-b,c-d"]  ← قص الممنتج باليد: مقاطع إعادة بالثواني + السكتات
#   bash run.sh palette [اسم]     ← لون الفيديو: يتبدّل تلقائياً عن آخر فيديو (الأسلوب نفسه)
#   bash run.sh transcribe         ← تفريغ بقطع 10 و15 ث (اقرأ t10.log و t15.log وصحّح بنفسك)
#   bash run.sh align              ← بعد build_caps.py: الكلمات بعد السكتات على حافة الصوت بالضبط
#   bash run.sh masks "1-100,2290-2500"   ← قصّ الشخص للحظات العمق: الشعر والإيد السريعة، بلا قطع من الخلفية (أرقام فريمات · MATTE=u2 للقديم)
#   bash run.sh preview 1.0 14.2 …        ← معاينة + sheet.jpg
#   bash run.sh voice              ← نبض الصوت لكل فريم (لـMV.voice «صوتك يرسم»)
#   bash run.sh render             ← رسم كل الفريمات (نصفين بالتوازي)
#   bash run.sh encode             ← صوت نظيف + مؤثرات + الغلاف أول فريم + ‎-14 LUFS + srt
#   bash run.sh check [ملف]        ← الفحص النهائي قبل التسليم: ❌ = لا تسلّم
#   bash run.sh style <ملف|رابط> <اسم>   ← قياس ستايل ريل مرجعي: القص والألوان والصوت + لوحات + مسودة
#   bash run.sh style-try <اسم> <ثانية>  ← قبل/بعد: الأصل جنب فريم من فيديو صلاح بألوان الستايل
set -e
KIT="$(cd "$(dirname "$0")" && pwd)"
export SALAH_HOME="${SALAH_HOME:-$HOME}"; WORK="${WORK:-$SALAH_HOME/salah-video/work}"
ENG=$KIT/engine   # محرّك مهارة صلاح: الرسم والمؤثرات وضبط الصوت والترجمة
M=$SALAH_HOME/models; T=$SALAH_HOME/salah-tools; FONTS=$SALAH_HOME/fonts
GF=https://raw.githubusercontent.com/google/fonts/main/ofl
export PUPPETEER_PATH=$T/node_modules/puppeteer-core
export CHROME_PATH="${CHROME_PATH:-$(ls -d /opt/pw-browsers/chromium-*/chrome-linux64/chrome 2>/dev/null | head -1)}"
case "$1" in
setup)
  mkdir -p $M $T; cd $T; [ -f package.json ] || npm init -y >/dev/null; npm i -s puppeteer-core@23.11.1
  pip install -q --break-system-packages sherpa-onnx soundfile onnxruntime opencv-python-headless pillow scipy numpy
  # الخطوط (SIL OFL) من مستودع Google Fonts
  mkdir -p $FONTS; for w in Regular Medium Bold ExtraBold Black; do [ -s $FONTS/Tajawal-$w.ttf ] || curl -sfL -o $FONTS/Tajawal-$w.ttf $GF/tajawal/Tajawal-$w.ttf; done
  [ -s $FONTS/Inter-VF.ttf ] || curl -sfL -o $FONTS/Inter-VF.ttf "$GF/inter/Inter%5Bopsz,wght%5D.ttf"
  [ -s $FONTS/Cairo-VF.ttf ] || curl -sfL -o $FONTS/Cairo-VF.ttf "$GF/cairo/Cairo%5Bslnt,wght%5D.ttf"
  # أصوات حقيقية (Kenney، رخصة CC0 = ملك عام) — تتحمّل هني، مش موزّعة مع المهارة. لو فشلت، المؤثرات المولّدة تشتغل
  mkdir -p $SALAH_HOME/sfx-cc0; for r in kenney-interface-sounds kenney-ui-audio; do [ -d $SALAH_HOME/sfx-cc0/$r ] || git clone -q --depth 1 https://github.com/Calinou/$r.git $SALAH_HOME/sfx-cc0/$r 2>/dev/null || echo "⚠️ ما تحمّلتش $r — المؤثرات المولّدة بتشتغل"; done
  # 500 مؤثر للمونتاج (سحبات وضربات وكتابة…، رخصة CC0) — مثبّتة على نسخة راجعناها
  F=$SALAH_HOME/sfx-cc0/free-sound-effects; [ -d $F/sfx ] || { mkdir -p $F && curl -sfL https://github.com/sat0oshi/free-sound-effects/archive/8bf25f5d6e7fd6b56fbed08f0e7381dfdabcfd1c.tar.gz | tar xz -C $F --strip-components=1; } || { rm -rf $F; echo "⚠️ مكتبة المؤثرات ما تحمّلتش — أصوات Kenney بتشتغل"; }
  # huggingface محجوب بالسحابة — الموديلات من GitHub releases
  [ -d $M/sherpa-onnx-whisper-turbo ] || (cd $M && curl -sL https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2 | tar xj)
  [ -f $M/silero_vad.onnx ] || curl -sL -o $M/silero_vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
  [ -s $M/face_detection_yunet.onnx ] || curl -sfL -o $M/face_detection_yunet.onnx https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx || echo "⚠️ كاشف الوجه ما تحمّلش — فحص الوجه بيتخطّى"
  [ -f $M/u2net_human_seg.onnx ] || curl -sL -o $M/u2net_human_seg.onnx https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx
  [ -s $M/rvm_resnet50_fp32.onnx ] || curl -sfL -o $M/rvm_resnet50_fp32.onnx https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_resnet50_fp32.onnx || { rm -f $M/rvm_resnet50_fp32.onnx; echo "⚠️ موديل القصّ الجديد ما تحمّلش — القصّ القديم (u2net) بيشتغل"; }
  [ -s $M/birefnet_tiny.onnx ] || curl -sfL -o $M/birefnet_tiny.onnx https://github.com/ZhengPeng7/BiRefNet/releases/download/v1/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx || { rm -f $M/birefnet_tiny.onnx; echo "⚠️ موديل الراس ما تحمّلش — القصّ بيشتغل بلا تدقيق الراس"; }
  echo "✅ setup";;
cut)   # قص الممنتج قبل init: السكتات الطويلة تتقصّر، والإعادات اللي تعطيها تنشال، والقص على أهدى نقطة صوت
  python3 $KIT/tools/cut.py "$2" "$3" "$4";;
init)
  mkdir -p $WORK/vfr $WORK/bt/person; rm -f $WORK/vfr/*.jpg $WORK/bt/person/*; cd $WORK   # فيديو جديد = فريمات جديدة بس
  ln -sf "$(realpath "$2")" src.mp4
  cp $ENG/engine.html $ENG/engine.js $KIT/kit/theme.json $KIT/kit/cover.html . ; cp $FONTS/*.ttf .
  D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 src.mp4)
  python3 -c "import json;d=round($D,3);json.dump({'keep':[[0,d]],'total':d,'src_dur':d,'tail':0},open('cut.json','w'))"
  ffmpeg -v error -i src.mp4 -vf fps=30 -q:v 3 -y vfr/%05d.jpg
  ffmpeg -v error -i src.mp4 -ac 1 -ar 16000 -y audio16k.wav
  ffmpeg -v error -i src.mp4 -vn -c:a copy -y voice_src.m4a
  python3 $ENG/orient.py src.mp4 vfr/00001.jpg   # اتجاه الفيديو: علامة تدوير الآيفون (2.4)
  echo "✅ init — المدة $D ث · $(ls vfr | wc -l) فريم";;
palette)
  cd $WORK; python3 - "$KIT" "$2" <<'PY'
import json, sys
kit, want = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else '')
P = json.load(open(kit + '/kit/palettes.json')); H = json.load(open(kit + '/palette-history.json'))['history']
last = H[-1]['palette'] if H else None; order = P['order']
name = want or order[(order.index(last) + 1) % len(order) if last in order else 0]
c = P['palettes'][name]; t = json.load(open('theme.json'))
t.update({k: c[k] for k in ('mustard', 'tealDeep', 'teal', 'cream', 'ink', 'good', 'bad')})
t.update({'acc': c['mustard'], 'clay': c['teal'], 'ink': c['ink'], 'onAcc': c['ink'], 'bg': c['cream'], 'palette': name})
json.dump(t, open('theme.json', 'w'), ensure_ascii=False, indent=1)
print('🎨', name, '—', c['label'], '(آخر فيديو:', last, ')  ← سجّله بـ palette-history.json بعد التسليم')
PY
  ;;
takes)   # قص الممنتج الآلي على الأصل: الإعادات تنشال (الأخيرة تبقى) + السكتات تتقصّر، وبعدها تفريغ الوصلات للتأكد
  cd $WORK; shift; python3 $ENG/takes.py . "$@"
  if [ -f takes.todo ]; then NEW=$(cat takes.todo); rm -f takes.todo
    rm -rf bt/person; mkdir -p bt/person
    for f in c10.json c15.json c10_vad.json c15_vad.json caps.json voice.json t10.log t15.log; do [ -f $f ] && mv -f $f orig/stale_$f; done
    bash "$KIT/run.sh" init "$NEW"; python3 $ENG/takes.py . stamp
    if [ -s takes_joins.txt ]; then echo "🔍 الوصلات بعد القص (وصلات الإعادات أول) — تأكد إن ما فيش كلمة طايحة ولا نتفة:"
      python3 $KIT/tools/win.py audio16k.wav $(cat takes_joins.txt) 2>/dev/null | tee takes_joins.log; fi; fi;;
transcribe)
  cd $WORK; python3 $KIT/tools/transcribe2.py audio16k.wav c10.json 10 > t10.log 2>&1; python3 $KIT/tools/transcribe2.py audio16k.wav c15.json 15 > t15.log 2>&1
  cat t10.log; echo ====; cat t15.log; echo "مقاطع الكلام (VAD): c10_vad.json — جمل غامضة: python3 $KIT/tools/win.py audio16k.wav 39.7-42.2 …";;
align)   # بعد build_caps.py: بداية كل كلمة بعد سكتة على حافة الصوت بالضبط
  cd $WORK; python3 $ENG/align.py .;;
voice)   # علو صوت المتكلم لكل فريم → voice.json (المحرّك يقراه تلقائيًا)
  cd $WORK; python3 $ENG/voice.py .;;
masks)
  cd $WORK   # القصّ الجديد (الجسم + تدقيق الراس + الحركة). PERSON_FAST=1 سريع · MATTE=u2 أو لو الموديل ما تحمّلش = القصّ القديم
  CUT=person.py; if [ "$MATTE" = u2 ] || [ ! -s $M/rvm_resnet50_fp32.onnx ]; then CUT=u2mask.py; fi
  python3 $KIT/tools/$CUT vfr bt/person cut "$2" > mask.log 2>&1 || { tail -5 mask.log; exit 1; }
  grep "⚠️" mask.log || true; echo "✅ ${CUT%.py}: $(ls bt/person | wc -l) فريم مقصوص";;
preview)
  cd $WORK; shift; cp $ENG/engine.js .; node $ENG/render.js . preview "$@" | grep -v "^معاينة" || true; python3 $ENG/sheet.py . sheet.jpg "$@";;
render)
  cd $WORK; rm -rf out; mkdir out; D=$(python3 -c "import json;print(json.load(open('caps.json'))['total'])"); H=$(python3 -c "print(round($D/2,2))")
  cp $ENG/engine.js .
  node $ENG/render.js . range 0 $H > r1.log 2>&1 & node $ENG/render.js . range $H $D > r2.log 2>&1 & wait
  grep -h "engine\]" r1.log r2.log | sort -u || true; echo "فريمات: $(ls out | grep -c jpg)";;
encode)
  cd $WORK; D=$(python3 -c "import json;print(json.load(open('caps.json'))['total'])"); F=$(python3 -c "print(round($D-0.45,3))")
  ffmpeg -v error -i voice_src.m4a -af "highpass=f=75,afftdn=nr=6:nf=-35,acompressor=threshold=-22dB:ratio=2.2:attack=12:release=180:makeup=2" -c:a aac -b:a 256k -ar 48000 -y cutz.mp4
  [ -f sfx.json ] || echo '{}' > sfx.json; python3 $ENG/sfx.py .   # بعد cutz: الفراغات تتقاس من الصوت النهائي
  [ -f cover.png ] || node $KIT/tools/cover.js .
  N=$(ls out | grep -c jpg)
  ffmpeg -v error -nostats -framerate 30 -i out/%05d.jpg -loop 1 -i cover.png -i cutz.mp4 -i sfx.wav -filter_complex "[1:v]format=rgba,trim=end_frame=3[cv];[0:v][cv]overlay=0:0:eof_action=pass,scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p[vo];[2:a]aresample=48000,apad=pad_dur=2[a0];[3:a]aresample=48000[s];[a0][s]amix=inputs=2:duration=first:normalize=0[am];[am]atrim=0:$D,asetpts=PTS-STARTPTS,afade=t=out:st=$F:d=0.45[ao]" -map "[vo]" -map "[ao]" -frames:v $N -c:v libx264 -preset veryfast -crf 21 -maxrate 6M -bufsize 12M -profile:v high -pix_fmt yuv420p -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -r 30 -c:a aac -b:a 192k -ar 48000 -movflags +faststart -y ad-final.mp4
  bash $ENG/master.sh ad-final.mp4 ad-master.mp4
  python3 $ENG/srt.py . ad-master;;
check)   # الفحص النهائي: يطلع بالرمز 3 لو فيه ❌
  cd $WORK
  if [ -f caps.json ] && [ "$NOFACE" != 1 ]; then   # ولا حرف على الوجه (NOFACE=1 يتخطّاه)
    cp $ENG/engine.js .; python3 $ENG/faces.py . && node $ENG/faceguard.js . > faceguard.log 2>&1 || echo "⚠️ فحص الوجه ما كملش — faceguard.log"; fi
  python3 $ENG/check.py . ${2:+"$(realpath "$2")"};;
style)   # قياس ستايل ريل مرجعي → $SALAH_HOME/salah-video/styles/<اسم>/
  [ -n "$2" ] || { echo "bash run.sh style <ملف|رابط> <اسم>"; exit 1; }
  python3 -c "import yt_dlp" 2>/dev/null || case "$2" in http*) pip install -q --break-system-packages yt-dlp || true;; esac
  python3 $ENG/style.py measure "$2" "$SALAH_HOME/salah-video/styles/${3:-ref}";;
style-try)
  cd $WORK; python3 $ENG/style.py try "$SALAH_HOME/salah-video/styles/$2" . "${3:-1.0}";;
*) sed -n 2,18p "$0";;
esac
