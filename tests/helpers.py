"""テスト共通: パス設定・JSTの時刻・一時データの作成。ネットワークは使わない。"""

from __future__ import annotations

import datetime
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import sale_common as sc  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
JST = sc.JST


def d(s: str) -> datetime.date:
    return datetime.date.fromisoformat(s)


def t(s: str) -> datetime.datetime:
    """'2026-12-10T21:00' → JST の aware datetime"""
    return datetime.datetime.fromisoformat(s).replace(tzinfo=JST)


def ev(**over) -> dict:
    """検証済みのイベント(内部用の項目つき)。start_at 等は over で上書き。"""
    raw = {"id": "rakuten-test", "platform": "rakuten", "title": "テストSALE", "kind": "large",
           "start_at": "2026-12-04T20:00:00+09:00", "end_at": "2026-12-11T01:59:00+09:00", "benefit": "",
           "entry_required": None, "official_url": "https://example.test/e", "source_url": "https://example.test/p",
           "first_seen": "2026-12-01", "last_seen": "2026-12-01"}
    raw.update(over)
    e, errs = sc.validate_event(raw, raw["id"])
    assert e is not None, errs
    return e


class TempData:
    """一時ディレクトリに data/(events と recurring.json)を作る with ブロック。"""

    def __init__(self, event_files=(), recurring=True, events_src=None):
        self.event_files = list(event_files)
        self.recurring = recurring
        self.events_src = events_src or (FIXTURES / "events")

    def __enter__(self) -> Path:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "data" / "events").mkdir(parents=True)
        for name in self.event_files:
            shutil.copy(self.events_src / f"{name}.json", base / "data" / "events" / f"{name}.json")
        if self.recurring:
            # 表示のテストは実データの更新に左右されないよう、固定の定例ルール(初期版の写し)を使う
            shutil.copy(FIXTURES / "recurring.json", base / "data" / "recurring.json")
        self.base = base
        return base

    def __exit__(self, *a):
        self.tmp.cleanup()


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
