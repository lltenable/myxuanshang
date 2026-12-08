"""从已有的 1600×900 画面读取可见悬赏；不连接设备。"""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs='+', type=Path)
    args = parser.parse_args()
    from PIL import Image
    from vision import Frame, SIZE
    from tracker_reader import scan
    for path in args.images:
        with Image.open(path) as image:
            if image.size != SIZE:
                parser.error(f'{path}: 需要 {SIZE} 的完整画面，实际为 {image.size}')
            rows = scan(Frame(image.convert('RGB')))
        print(json.dumps({'image': str(path), 'rows': rows}, ensure_ascii=False))


if __name__ == '__main__':
    main()
