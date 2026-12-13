# مهارة صلاح — اتجاه الفيديو: python3 orient.py <video> <frame.jpg>
# © 2026 صلاح الشعافي. جميع الحقوق محفوظة — All rights reserved (LICENSE).
#
# الآيفون يخزّن بعض الفيديو الطولي بالعرض ويحط معاه علامة تدوير. هذا الملف يحسب المقاس الحقيقي
# على الشاشة (بعد العلامة) ويتأكد إن الفريمات المستخرجة طلعت بنفس الاتجاه.
#   يطلع بالرمز 4 لو الفريمات بغير اتجاه الفيديو (لا تكمّل)، ويحذّر لو الفيديو بالعرض.
import json, subprocess, sys
from PIL import Image


def screen_size(path):
    """(العرض، الطول، زاوية العلامة) كما يبان الفيديو على الشاشة."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=width,height:stream_side_data=rotation:stream_tags=rotate', '-of', 'json', path],
                         capture_output=True, text=True).stdout
    st = (json.loads(out or '{}').get('streams') or [{}])[0]
    w, h = int(st.get('width', 0)), int(st.get('height', 0))
    turn = next((int(float(sd['rotation'])) for sd in st.get('side_data_list', []) if 'rotation' in sd), 0)
    turn = turn or int(float(st.get('tags', {}).get('rotate', 0) or 0))
    return (h, w, turn) if turn % 180 else (w, h, turn)


if __name__ == '__main__':
    w, h, turn = screen_size(sys.argv[1])
    fw, fh = Image.open(sys.argv[2]).size
    tag = f' (مخزّن بعلامة تدوير {turn}°)' if turn % 360 else ''
    print(f'📐 الفيديو على الشاشة {w}×{h}{tag} · الفريمات {fw}×{fh}')
    if (fw > fh) != (w > h):
        print('❌ الفريمات طلعت بغير اتجاه الفيديو — وقّف وشوف الملف قبل ما تكمّل'); sys.exit(4)
    if w > h:
        print('⚠️ الفيديو بالعرض مش طولي — الريل 9:16، فيه قص كبير من الجنبين')
