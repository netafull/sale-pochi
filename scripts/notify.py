#!/usr/bin/env python3
"""ntfy (https://ntfy.sh/) で更新の失敗を知らせる。

このサイトは巡回しない(データは人が足す)ので、新着の要約通知は無い。
毎朝の再生成(update.yml)が失敗したときだけ鳴らす。

トピック名は GitHub Secrets (NTFY_TOPIC) で管理し、リポジトリには書かない
(公開リポジトリなので、トピック名が漏れると誰でも通知を送りつけられる)。

使い方:
  python3 scripts/notify.py --failure   更新が失敗したことを知らせる

必要な環境変数:
  NTFY_TOPIC : ntfyのトピック名 (未設定なら何もしない)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

SITE_NAME = "セールカレンダーポチ"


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

    print("usage: notify.py --failure", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
