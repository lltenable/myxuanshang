from pathlib import Path
from PIL import Image
ROOT = Path('.')
runs = sorted((ROOT/'runs').rglob('*.png'))
ok = [p for p in runs if Image.open(p).size == (1600,900)]
bad = [p for p in runs if Image.open(p).size != (1600,900)]
print('runs png', len(runs), 'ok', len(ok), 'bad', len(bad))
probe = sorted((ROOT/'probe').glob('*.png'))
print('probe', len(probe), 'ok', sum(1 for p in probe if Image.open(p).size==(1600,900)))
print('bad samples', [p.name for p in bad[:8]])
