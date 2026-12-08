import re
from pathlib import Path
p = Path(r'C:\Users\Administrator\Desktop\自动悬赏\.venv\Lib\site-packages\rapidocr_onnxruntime\config.yaml')
text = p.read_text(encoding='utf-8')
backup = p.with_suffix('.yaml.bak')
if not backup.exists():
    backup.write_text(text, encoding='utf-8')
new = text.replace('use_cuda: false', 'use_cuda: true')
p.write_text(new, encoding='utf-8')
print('替换处数:', text.count('use_cuda: false'))
print('现在 use_cuda 行:')
for line in new.splitlines():
    if 'use_cuda' in line: print('  ', line.strip())
