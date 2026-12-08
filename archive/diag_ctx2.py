import numpy as np
from pathlib import Path
from PIL import Image
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import pieces_of, TRACK
# 看清这两条到底是什么任务的目标行：打印整块追踪栏上下文
p = list(Path('runs').rglob('0003-accept_receipt.png'))[0]
f = Frame(p)
rows = reader._rows(f); lines = ocr.read_lines(f, TRACK)
print('== 整栏 OCR ==')
for y,t in lines: print(f'  {y:6.1f} {t!r}')
print('== 行结构 ==')
for row in rows:
    tag = 'head' if row['kind']=='head' else ('sub red' if row['red'] else 'sub')
    print(f"  y={row['y0']} {tag} yellow={row.get('yellow')}")
