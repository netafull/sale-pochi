#!/usr/bin/env python3
"""ntfy (https://ntfy.sh/) で更新の失敗を知らせる。

このサイトは巡回しない(データは人が足す)ので、新着の要約通知は無い。
毎朝の再生成(update.yml)が失敗したときと、検証で除外されたデータ(壊れたイベント・ルール)が
あったときに鳴らす。除外は失敗にはしない(生成は続く)。

トピック名は GitHub Secrets (NTFY_TOPIC) で管理し、リポジトリには書かない
(公開リポジトリなので、トピック名が漏れると誰でも通知を送りつけられる)。

使い方:
  python3 scripts/notify.py --failure   更新が失敗したことを知らせる
  python3 scripts/notify.py --warnings  data/ の検証で除外されたデータがあれば知らせる(無ければ何もしない)

必要な環境変数:
  NTFY_TOPIC : ntfyのトピック名 (未設定なら何もしない)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

SITE_NAME = "セールカレンダーポチ"
ROOT = Path(__file__).resolve().parent.parent
MAX_NAMES = 5   # 通知文に並べるファイル名の上限(超えた分は「ほか n件」)


def send(topic: str, title: str, message: str, click: str = "", priority: int = 0) -> None:
    payload: dict = {"topic": topic, "title": title, "message": message}
    if click:
        payload["click"] = click
    if priority:
        payload["priority"] = priority
    req = urllib.request.Request(
        "https://ntfy.sh/",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def _run_click() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    return f"{server}/{repo}/actions/runs/{run_id}" if repo and run_id else ""


def failure_message() -> tuple[str, str]:
    return (f"{SITE_NAME}: 更新に失敗しました",
            "本日の再生成が失敗しました。サイトは前回の内容のままです(カレンダーの今日の位置・開催中の表示が古くなります)。実行ログを確認してください。")


def warnings_message(warnings: list[str]) -> tuple[str, str]:
    """検証の警告(「ファイル名: 除外しました。…」)から、除外件数とファイル名だけの短い通知文を作る。"""
    names = []
    for w in warnings:
        name = w.split(": ", 1)[0]
        if name not in names:
            names.append(name)
    shown = "、".join(names[:MAX_NAMES]) + (f" ほか{len(names) - MAX_NAMES}件" if len(names) > MAX_NAMES else "")
    return (f"{SITE_NAME}: 除外されたデータが{len(warnings)}件あります",
            f"検証で除外されました（サイトには出ません）: {shown}。実行ログの警告を確認してください。")


def collect_warnings() -> list[str]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import validate  # 遅延import(失敗通知だけなら不要)
    return validate.validate_all(ROOT / "data")[2]


def main() -> int:
    args = sys.argv[1:]
    topic = os.environ.get("NTFY_TOPIC", "")
    if not topic:
        print("NTFY_TOPIC未設定のため通知はスキップします")
        return 0

    if "--failure" in args:
        title, body = failure_message()
        try:
            send(topic, title, body, _run_click())
            print("失敗を通知しました")
        except (urllib.error.URLError, OSError) as e:
            print(f"[warn] ntfy通知に失敗しました: {e}", file=sys.stderr)
        return 0

    if "--warnings" in args:
        try:
            warnings = collect_warnings()
        except Exception as e:  # 通知の準備で落ちても更新は止めない
            print(f"[warn] 検証の警告を集められませんでした: {e}", file=sys.stderr)
            return 0
        if not warnings:
            print("除外されたデータはありません")
            return 0
        title, body = warnings_message(warnings)
        print(f"{title}\n{body}")
        try:
            send(topic, title, body, _run_click())
            print("除外を通知しました")
        except (urllib.error.URLError, OSError) as e:
            print(f"[warn] ntfy通知に失敗しました: {e}", file=sys.stderr)
        return 0

    print("usage: notify.py --failure | --warnings", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
