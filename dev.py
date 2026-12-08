"""开发辅助：截图、点击、裁模板、查看裁剪区。仅用于搭建模板库和排查。"""
import argparse
import subprocess
import sys
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

from vision import ROOT, UI_DIR, WORD_DIR, BRIGHT

CONSOLE = 'D:/leidian/LDPlayer14/ldconsole.exe'
PROBE = ROOT / 'probe'


def adb(index, command):
    return subprocess.check_output([CONSOLE, 'adb', '--index', str(index), '--command', command],
                                   stderr=subprocess.STDOUT, timeout=20)


def shot(index, name):
    PROBE.mkdir(exist_ok=True)
    remote = f'/data/local/tmp/dev-{uuid.uuid4().hex}.png'
    path = PROBE / f'{name}.png'
    path.unlink(missing_ok=True)
    adb(index, f'shell screencap -p {remote}')
    try:
        adb(index, f'pull {remote} "{path}"')
    finally:
        adb(index, f'shell rm -f {remote}')
    return path


def tap(index, x, y, wait=0.6):
    adb(index, f'shell input tap {x} {y}')
    time.sleep(wait)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['shot', 'tap', 'word', 'ui', 'view', 'swipe'])
    ap.add_argument('args', nargs='*')
    ap.add_argument('--index', type=int, default=4)
    ap.add_argument('--thr', type=int, default=BRIGHT)
    ap.add_argument('--invert', action='store_true')
    a = ap.parse_args()

    if a.action == 'shot':
        print(shot(a.index, a.args[0]))
    elif a.action == 'tap':
        tap(a.index, int(a.args[0]), int(a.args[1]))
        print('tapped', a.args[0], a.args[1])
    elif a.action == 'swipe':
        adb(a.index, f'shell input swipe {a.args[0]} {a.args[1]} {a.args[2]} {a.args[3]} {a.args[4]}')
        time.sleep(0.6)
        print('swiped')
    elif a.action == 'view':
        src = Path(a.args[0])
        if not src.exists():
            src = PROBE / src.name
        x0, y0, x1, y1 = map(int, a.args[1:5])
        out = PROBE / 'view.png'
        Image.open(src).convert('RGB').crop((x0, y0, x1, y1)).save(out)
        print(out, f'{x1-x0}x{y1-y0}')
    elif a.action in ('word', 'ui'):
        src = Path(a.args[0])
        if not src.exists():
            src = PROBE / src.name
        x0, y0, x1, y1 = map(int, a.args[1:5])
        name = a.args[5]
        image = Image.open(src).convert('RGB').crop((x0, y0, x1, y1))
        if a.action == 'word':
            WORD_DIR.mkdir(parents=True, exist_ok=True)
            array = np.asarray(image).max(axis=2)
            mask = ((array < a.thr) if a.invert else (array > a.thr))
            out = WORD_DIR / f'{name}.png'
            Image.fromarray((mask * 255).astype(np.uint8)).save(out)
            print(out, image.size, 'ink=%.3f' % mask.mean())
        else:
            UI_DIR.mkdir(parents=True, exist_ok=True)
            out = UI_DIR / f'{name}.png'
            image.save(out)
            print(out, image.size)


if __name__ == '__main__':
    sys.exit(main())
