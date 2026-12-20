"""Report [x, y, width, height] for the first frame of each bitmap."""
import argparse
import json
import sys
from PIL import Image, ImageOps


def bounds(channel, threshold):
    box = channel.point([255 if i >= threshold else 0 for i in range(256)]).getbbox()
    if box:
        x, y, right, bottom = box
        return [x, y, right - x, bottom - y]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+")
    parser.add_argument("--alpha", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.alpha <= 255:
        parser.error("--alpha must be 1..255")
    failed = False
    for path in args.images:
        result = {"path": path, "alpha": args.alpha}
        try:
            with Image.open(path) as image:
                rgba = ImageOps.exif_transpose(image).convert("RGBA")
                channel = rgba.getchannel("A")
                result.update(size=rgba.size, visible=bounds(channel, 1),
                              threshold_box=bounds(channel, args.alpha))
                failed |= result["threshold_box"] is None
        except (OSError, ValueError) as exc:
            result["error"] = str(exc)
            failed = True
        print(json.dumps(result, ensure_ascii=False))
    return int(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
