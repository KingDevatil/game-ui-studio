"""Compare two nonempty maps of element names to [x,y,width,height]."""
import argparse
from decimal import Decimal, InvalidOperation
import json
import math
import sys
from pathlib import Path


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate name")
    return data


def load(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_float=Decimal, parse_int=Decimal)
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{path}: expected a nonempty object")
    for name, rect in data.items():
        if (not name.strip() or not isinstance(rect, list) or len(rect) != 4
                or any(not isinstance(v, Decimal) or not math.isfinite(v) for v in rect)
                or min(rect[2:]) <= 0):
            raise ValueError(f"{path}: invalid rectangle for {name!r}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--tolerance", required=True)
    args = parser.parse_args()
    try:
        tolerance = Decimal(args.tolerance)
    except InvalidOperation:
        parser.error("Expected a decimal tolerance")
    if not tolerance.is_finite() or not math.isfinite(tolerance) or tolerance < 0:
        parser.error("Provide a finite, nonnegative tolerance")
    try:
        ref, actual = load(args.reference), load(args.actual)
    except (OSError, ValueError, OverflowError, InvalidOperation) as exc:
        parser.error(str(exc))
    rows = []
    for name in sorted(ref.keys() | actual.keys()):
        row = dict(name=name, reference=ref.get(name), actual=actual.get(name))
        if name not in ref:
            row["status"] = "extra"
        elif name not in actual:
            row["status"] = "missing"
        else:
            delta = [a - r for a, r in zip(actual[name], ref[name])]
            row.update(delta=delta, status="within" if max(map(abs, delta)) <= tolerance else "outside")
        rows.append(row)
    # Keep decimal arithmetic through the comparison, then emit JSON numbers.
    print(json.dumps(dict(tolerance=tolerance, elements=rows), indent=2,
                     default=float, ensure_ascii=False, allow_nan=False))
    return int(any(item["status"] != "within" for item in rows))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
