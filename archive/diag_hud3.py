from PIL import Image
import bounty, ocr
from vision import Frame
tpl = Image.open('templates/word/scene_yufeng.png')
print('scene_yufeng.png size', tpl.size, tpl.mode)
print('SCENE_HUD_BOX', bounty.SCENE_HUD_BOX, '| HUD_CITY', bounty.HUD_CITY, '| SCENE_TEMPLATES', bounty.SCENE_TEMPLATES)
for name in ('0020-tracker.png','0025-tracker.png','0030-tracker.png','0035-tracker.png','0040-stop.png'):
    f = Frame('runs/liveverify/20261207-220841-998145/' + name)
    hits = {}
    for thr in (0.55,0.65,0.75,0.85):
        try: h = f.find('scene_yufeng', bounty.SCENE_HUD_BOX, thr=thr)
        except Exception as e: h = 'ERR:'+str(e)
        hits[thr] = None if h is None else (round(h.score,3), h.x, h.y, h.w, h.h)
    print(name, 'battle', bounty.in_battle(f), 'chat', bounty.chat_visible(f))
    print('   box ocr   ', ocr.read_lines(f, bounty.SCENE_HUD_BOX))
    print('   wide ocr  ', ocr.read_lines(f, (1280,0,1598,60)))
    print('   find      ', hits)
    Image.fromarray(f.crop((1280,0,1600,60))).resize((1280,240), Image.LANCZOS).save('runs/hud-' + name)
print('dumped')
