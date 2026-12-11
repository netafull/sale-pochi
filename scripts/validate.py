#!/usr/bin/env python3
"""data/events/*.json と data/recurring.json を検証して、問題を警告として表示する。

壊れたファイルは生成時にも除外される(ビルドは止めない)ので、通常は終了コード 0。
--strict を付けると、警告が1件でもあれば終了コード 1(PRのチェックなどで使う)。

  python3 scripts/validate.py
  python3 scripts/validate.py --strict
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sale_common as sc  # noqa: E402


def validate_all(data_dir: Path) -> tuple[int, int, list[str]]:
    """(有効なイベント数, 有効なルール数, 警告の一覧)"""
    events, w1 = sc.load_events(Path(data_dir) / "events")
    rules, w2 = sc.load_recurring(Path(data_dir) / "recurring.json")
    return len(events), len(rules), w1 + w2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="セールカレンダーポチのデータ検証")
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--strict", action="store_true", help="警告があれば終了コード1にする")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    n_ev, n_rule, warnings = validate_all(Path(args.data_dir))
    for w in warnings:
        print(f"警告: {w}")
    print(f"検証: イベント {n_ev}件・定例ルール {n_rule}件が有効、警告 {len(warnings)}件")
    return 1 if (args.strict and warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
