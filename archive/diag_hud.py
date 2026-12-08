import bounty, ocr, json
from PIL import Image
d = bounty.Device(4)
f = d.screen()
f.rgb  # keep
img = Image.fromarray(f.rgb)
img.save(r'runs\\diag-hud.png')
crop = img.crop((1280, 0, 1600, 60)); crop = crop.resize((crop.width*3, crop.height*3), Image.LANCZOS)
crop.save(r'runs\\diag-hud-crop.png')
print('SCENE_HUD_BOX OCR:', ocr.read_lines(f, bounty.SCENE_HUD_BOX))
print('wide HUD OCR:', ocr.read_lines(f, (1280,0,1598,60)))
for thr in (0.60,0.70,0.75,0.80,0.85):
    try:
        hit = f.find('scene_yufeng', bounty.SCENE_HUD_BOX, thr=thr)
    except Exception as e:
        hit = f'ERR {e}'
    print('find scene_yufeng thr=', thr, '->', hit)
print('current_scene ->', bounty.current_scene(f))
print('tracker rows ->', len(bounty.tracker_rows(f)))
