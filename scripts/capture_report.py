"""Summarize captured payloads: for each decision point, the union of JSON keys with types + examples.

Usage: python scripts/capture_report.py [captures_dir]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def walk(obj, prefix, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk(v, f"{prefix}.{k}" if prefix else str(k), out)
    elif isinstance(obj, list):
        if not obj:
            out[prefix + "[]"].append(obj)
        for v in obj[:5]:
            walk(v, prefix + "[]", out)
    else:
        out[prefix or "<root>"].append(obj)


def main() -> None:
    cap_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "captures"
    points = sorted(p for p in cap_dir.iterdir() if p.is_dir()) if cap_dir.exists() else []
    if not points:
        print(f"No captures in {cap_dir}")
        return
    for point in points:
        files = sorted(point.glob("*.json"))
        keys: dict[str, list] = defaultdict(list)
        headers: set[str] = set()
        parse_errors = 0
        for f in files:
            rec = json.loads(f.read_text(encoding="utf-8"))
            headers.update(rec.get("headers", {}).keys())
            if rec.get("parse_error"):
                parse_errors += 1
            walk(rec.get("json"), "", keys)
        print(f"\n=== {point.name}  ({len(files)} captures, {parse_errors} non-JSON)  "
              f"first={files[0].name if files else '-'} last={files[-1].name if files else '-'}")
        print(f"headers: {', '.join(sorted(headers))}")
        for key in sorted(keys):
            vals = keys[key]
            types = sorted({type(v).__name__ for v in vals})
            examples = []
            for v in vals:
                s = json.dumps(v, ensure_ascii=False)[:60]
                if s not in examples:
                    examples.append(s)
                if len(examples) == 3:
                    break
            print(f"  {key:<45} {'/'.join(types):<18} seen={len(vals):<4} e.g. {' | '.join(examples)}")


if __name__ == "__main__":
    main()
