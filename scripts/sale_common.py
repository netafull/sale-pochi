"""セールカレンダーポチの共通部品: 日時・イベントの読み込みと検証・定例ルールの展開・状態判定・カレンダーの帯。

標準ライブラリだけ。日時の判定はすべて JST(+09:00)。

終了時刻の読み方: 「1:59」のように分まで書かれた終了時刻は、その分の終わりまでを含む
(公式の「12月11日(金)1:59まで」は 1:59:59 まで開催中)。T01:59 と T01:59:00 は同じ意味。内部では
「終了の直後の瞬間(排他的)」= end_at + 1分(秒が00でない 23:59:59 のような指定なら + 1秒)を持ち、
now >= その瞬間 で終了とする。
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

JST = datetime.timezone(datetime.timedelta(hours=9))

PLATFORM_SLUGS = ("amazon", "rakuten", "yahoo", "yodobashi")
KINDS = {"large": "大型セール", "seasonal": "季節特集", "regular": "定例"}
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # datetime.weekday() の並び(月=0)
WEEKDAY_JA = "月火水木金土日"

STATE_LABEL = {"active": "開催中", "upcoming": "近日開始", "ended": "終了"}

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?\+09:00$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

REQUIRED_EVENT_FIELDS = ("id", "platform", "title", "kind", "start_at", "official_url", "source_url", "first_seen")


# ---------------------------------------------------------------------------
# 日時
# ---------------------------------------------------------------------------

def parse_jst(s: str) -> tuple[datetime.datetime, bool]:
    """JSTのISO 8601(例 2026-12-04T20:00+09:00)を (aware datetime, 秒の指定があったか) にする。形式違いは ValueError。"""
    if not isinstance(s, str) or not _DATETIME_RE.match(s):
        raise ValueError(f"日時は JST の ISO 8601(例 2026-12-04T20:00:00+09:00)で書いてください: {s!r}")
    dt = datetime.datetime.fromisoformat(s)  # 存在しない日付・25時などは ValueError
    return dt, s.count(":") >= 3  # "T20:00:00+09:00" は : が3つ(時分秒+オフセット)


def end_exclusive(end_at: str) -> datetime.datetime:
    """終了時刻の「直後の瞬間」(この瞬間以降は終了)。秒が 00(または省略)なら分の終わりまで(+1分)、
    23:59:59 のように秒まで指定していれば +1秒。"""
    dt, _ = parse_jst(end_at)
    return dt + (datetime.timedelta(minutes=1) if dt.second == 0 else datetime.timedelta(seconds=1))


def jst_now() -> datetime.datetime:
    return datetime.datetime.now(JST)


def at_jst(date: datetime.date, hour: int = 0, minute: int = 0) -> datetime.datetime:
    return datetime.datetime(date.year, date.month, date.day, hour, minute, tzinfo=JST)


def jp_date(d: datetime.date, weekday: bool = True) -> str:
    """2026年12月28日（月）"""
    s = f"{d.year}年{d.month}月{d.day}日"
    return s + (f"（{WEEKDAY_JA[d.weekday()]}）" if weekday else "")


def hm(dt: datetime.datetime) -> str:
    return f"{dt.hour}:{dt.minute:02d}"


def jp_datetime(dt: datetime.datetime) -> str:
    """2026年12月4日（金）20:00"""
    return f"{jp_date(dt.date())}{hm(dt)}"


def short_datetime(dt: datetime.datetime, ref: datetime.date) -> str:
    """12月4日 20:00(今年以外は年も)。"""
    y = "" if dt.year == ref.year else f"{dt.year}年"
    return f"{y}{dt.month}月{dt.day}日 {hm(dt)}"


# ---------------------------------------------------------------------------
# イベントの読み込みと検証
# ---------------------------------------------------------------------------

def _https(s) -> bool:
    return isinstance(s, str) and s.startswith("https://") and len(s) > len("https://") and " " not in s


def validate_event(raw, stem: str) -> tuple[dict | None, list[str]]:
    """1件のイベントJSONを検証する。(内部用の項目を足した dict, エラー一覧)。エラーがあれば dict は None。"""
    errs: list[str] = []
    if not isinstance(raw, dict):
        return None, ["JSONの最上位がオブジェクトではありません"]
    for k in REQUIRED_EVENT_FIELDS:
        v = raw.get(k)
        if v is None or (isinstance(v, str) and not v.strip()):
            errs.append(f"必須項目 {k} がありません")
    if errs:
        return None, errs
    if not _ID_RE.match(str(raw["id"])):
        errs.append(f"id は半角小文字・数字・-・_ だけにしてください: {raw['id']!r}")
    elif raw["id"] != stem:
        errs.append(f"id {raw['id']!r} がファイル名 {stem!r} と一致しません")
    if raw["platform"] not in PLATFORM_SLUGS:
        errs.append(f"platform は {'/'.join(PLATFORM_SLUGS)} のどれか: {raw['platform']!r}")
    elif _ID_RE.match(str(raw["id"])) and not str(raw["id"]).startswith(raw["platform"] + "-"):
        errs.append(f"id は「{raw['platform']}-」で始めてください(例 {raw['platform']}-supersale-202612): {raw['id']!r}")
    # kind は文字列であることを先に確かめる(配列・オブジェクトは dict への in で TypeError になるため)
    if not isinstance(raw["kind"], str) or raw["kind"] not in KINDS:
        errs.append(f"kind は {'/'.join(KINDS)} のどれか: {raw['kind']!r}")
    start = end_x = None
    try:
        start, _ = parse_jst(raw["start_at"])
    except ValueError as e:
        errs.append(f"start_at: {e}")
    if raw.get("end_at") is not None:
        try:
            parse_jst(raw["end_at"])
            end_x = end_exclusive(raw["end_at"])
        except ValueError as e:
            errs.append(f"end_at: {e}")
    if start is not None and end_x is not None and end_x <= start:
        errs.append("end_at が start_at より前です(start <= end にしてください)")
    if not _https(raw["official_url"]):
        errs.append(f"official_url は https:// で始まるURLにしてください: {raw['official_url']!r}")
    if not _https(raw["source_url"]):
        errs.append(f"source_url は https:// で始まるURLにしてください: {raw['source_url']!r}")
    for k in ("first_seen", "last_seen"):
        v = raw.get(k)
        if v is not None and not (isinstance(v, str) and _DATE_RE.match(v) and _valid_date(v)):
            errs.append(f"{k} は YYYY-MM-DD で書いてください: {v!r}")
    if raw.get("entry_required") not in (True, False, None):
        errs.append("entry_required は true / false / null のどれか")
    for k in ("title", "benefit"):
        if raw.get(k) is not None and not isinstance(raw[k], str):
            errs.append(f"{k} は文字列にしてください")
    if errs:
        return None, errs
    ev = {k: raw.get(k) for k in ("id", "platform", "title", "kind", "start_at", "end_at", "benefit",
                                  "entry_required", "official_url", "source_url", "first_seen", "last_seen")}
    ev["benefit"] = ev["benefit"] or ""
    ev["last_seen"] = ev["last_seen"] or ev["first_seen"]
    ev["_start"] = start
    ev["_end_x"] = end_x  # None なら終了日未定
    return ev, []


def _valid_date(s: str) -> bool:
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def load_events(events_dir: Path) -> tuple[list[dict], list[str]]:
    """data/events/*.json を読む。壊れたファイルは警告にして除外する(ビルドは止めない)。"""
    events, warnings = [], []
    d = Path(events_dir)
    if not d.is_dir():
        return events, warnings
    for f in sorted(d.glob("*.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            warnings.append(f"{f.name}: 読み込めないため除外しました ({e})")
            continue
        try:
            ev, errs = validate_event(raw, f.stem)
        except Exception as e:  # 想定外の型の値などで検証が落ちても、そのファイルだけ除外して続ける
            ev, errs = None, [f"検証中に想定外のエラー ({type(e).__name__}: {e})"]
        if errs:
            warnings.append(f"{f.name}: 除外しました。" + " / ".join(errs))
        else:
            events.append(ev)
    return events, warnings


# ---------------------------------------------------------------------------
# 状態・「あと何日」
# ---------------------------------------------------------------------------

def status_of(ev: dict, now: datetime.datetime) -> str:
    """active(開催中) / upcoming(近日開始) / ended(終了)。保存せず、毎回今の時刻から決める。"""
    if now < ev["_start"]:
        return "upcoming"
    end_x = ev["_end_x"]
    if end_x is not None and now >= end_x:
        return "ended"
    return "active"


def end_date_of(ev: dict) -> datetime.date | None:
    """最後に開催している日(JST)。終了 1:59 なら、その日。終了日未定は None。"""
    end_x = ev["_end_x"]
    if end_x is None:
        return None
    return (end_x - datetime.timedelta(seconds=1)).date()


def days_left(ev: dict, today: datetime.date) -> int | None:
    e = end_date_of(ev)
    return (e - today).days if e else None


def left_label(ev: dict, today: datetime.date) -> str:
    n = days_left(ev, today)
    if n is None or n < 0:
        return ""
    return "本日まで" if n == 0 else f"あと{n}日"


def starts_label(ev: dict, today: datetime.date) -> str:
    n = (ev["_start"].date() - today).days
    if n < 0:
        return ""
    return "本日開始" if n == 0 else ("明日開始" if n == 1 else f"{n}日後に開始")


def sort_active(events: list[dict]) -> list[dict]:
    """終了が近い順。終了日未定のものは最後。"""
    far = datetime.datetime.max.replace(tzinfo=JST)
    return sorted(events, key=lambda e: (e["_end_x"] or far, e["_start"], e["id"]))


def sort_upcoming(events: list[dict]) -> list[dict]:
    return sorted(events, key=lambda e: (e["_start"], e["id"]))


# ---------------------------------------------------------------------------
# 定例のお得な日(recurring.json)
# ---------------------------------------------------------------------------

def _validate_schedule(s) -> list[str]:
    if not isinstance(s, dict):
        return ["schedule はオブジェクトか null にしてください"]
    t = s.get("type")
    if t == "monthly_days":
        days = s.get("days")
        if not (isinstance(days, list) and days and all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 31 for x in days)):
            return ["monthly_days の days は 1〜31 の整数のリスト"]
    elif t == "weekly":
        if s.get("weekday") not in WEEKDAYS:
            return [f"weekly の weekday は {'/'.join(WEEKDAYS)} のどれか"]
    elif t == "nth_weekday":
        nth = s.get("nth")
        if s.get("weekday") not in WEEKDAYS:
            return [f"nth_weekday の weekday は {'/'.join(WEEKDAYS)} のどれか"]
        if not (isinstance(nth, list) and nth and all(isinstance(x, int) and not isinstance(x, bool) and x in (1, 2, 3, 4, 5, -1) for x in nth)):
            return ["nth_weekday の nth は 1〜5 または -1(最終)のリスト"]
    elif t == "dates":
        dates = s.get("dates")
        if not isinstance(dates, list):
            return ["dates の dates は YYYY-MM-DD の文字列のリスト(空でもよい)"]
        for x in dates:
            if not (isinstance(x, str) and _DATE_RE.match(x) and _valid_date(x)):
                return [f"dates に不正な日付があります(YYYY-MM-DD で、実在する日): {x!r}"]
    else:
        return [f"schedule.type は monthly_days / weekly / nth_weekday / dates のどれか: {t!r}"]
    return []


def validate_rule(raw) -> tuple[dict | None, list[str]]:
    errs: list[str] = []
    if not isinstance(raw, dict):
        return None, ["ルールがオブジェクトではありません"]
    for k in ("id", "platform", "title"):
        if not (isinstance(raw.get(k), str) and raw[k].strip()):
            errs.append(f"必須項目 {k} がありません")
    if errs:
        return None, errs
    if not _ID_RE.match(raw["id"]):
        errs.append(f"id は半角小文字・数字・-・_ だけ: {raw['id']!r}")
    if raw["platform"] not in PLATFORM_SLUGS:
        errs.append(f"platform は {'/'.join(PLATFORM_SLUGS)} のどれか: {raw['platform']!r}")
    if raw.get("schedule") is not None:
        errs += _validate_schedule(raw["schedule"])
    if raw.get("entry_required") not in (True, False, None):
        errs.append("entry_required は true / false / null のどれか")
    url = raw.get("official_url") or ""
    if url and not _https(url):
        errs.append(f"official_url は空か https:// で始まるURL: {url!r}")
    asof = raw.get("benefit_as_of") or ""
    if asof and not _MONTH_RE.match(asof):
        errs.append(f"benefit_as_of は YYYY-MM: {asof!r}")
    for k in ("hours", "benefit", "basis", "verified_at"):
        if raw.get(k) is not None and not isinstance(raw[k], str):
            errs.append(f"{k} は文字列にしてください")
    if errs:
        return None, errs
    rule = {k: raw.get(k) for k in ("id", "platform", "title", "schedule", "hours", "benefit", "benefit_as_of",
                                    "entry_required", "official_url", "basis", "verified_at")}
    for k in ("hours", "benefit", "benefit_as_of", "official_url", "basis", "verified_at"):
        rule[k] = rule[k] or ""
    return rule, []


def load_recurring(path: Path) -> tuple[list[dict], list[str]]:
    p = Path(path)
    if not p.is_file():
        return [], []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        return [], [f"{p.name}: 読み込めないため定例ルールを使いません ({e})"]
    items = raw.get("rules") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], [f"{p.name}: rules のリストがありません"]
    rules, warnings, seen = [], [], set()
    for i, r in enumerate(items):
        try:
            rule, errs = validate_rule(r)
        except Exception as e:  # 想定外の型の値などで検証が落ちても、そのルールだけ除外して続ける
            rule, errs = None, [f"検証中に想定外のエラー ({type(e).__name__}: {e})"]
        label = f"{p.name} rules[{i}]" + (f"({r.get('id')})" if isinstance(r, dict) and r.get("id") else "")
        if rule is not None and rule["id"] in seen:
            rule, errs = None, [f"id {r['id']!r} が重複しています"]
        if rule is None:
            warnings.append(f"{label}: 除外しました。" + " / ".join(errs))
            continue
        seen.add(rule["id"])
        rules.append(rule)
    return rules, warnings


def expand_rule(rule: dict, year: int, month: int) -> list[datetime.date]:
    """その月の開催日。schedule が null のルールは空。存在しない日付(2月30日・31日が無い月)は飛ばす。"""
    s = rule.get("schedule")
    if not s:
        return []
    last = _days_in_month(year, month)
    t = s["type"]
    if t == "dates":  # 発表された日付を手動で登録する型。その月の分だけ、重複は1つにする
        return sorted({datetime.date.fromisoformat(x) for x in s["dates"]
                       if x.startswith(f"{year:04d}-{month:02d}-")})
    if t == "monthly_days":
        return [datetime.date(year, month, d) for d in sorted(set(s["days"])) if d <= last]
    wd = WEEKDAYS.index(s["weekday"])
    same = [datetime.date(year, month, d) for d in range(1, last + 1)
            if datetime.date(year, month, d).weekday() == wd]
    if t == "weekly":
        return same
    out = []
    for n in sorted(set(s["nth"])):
        if n == -1:
            out.append(same[-1])
        elif n <= len(same):
            out.append(same[n - 1])
    return sorted(set(out))


def _days_in_month(year: int, month: int) -> int:
    nxt = datetime.date(year + (month == 12), month % 12 + 1, 1)
    return (nxt - datetime.timedelta(days=1)).day


def rule_dates_in_range(rules: list[dict], start: datetime.date, end: datetime.date) -> dict:
    """start〜end(両端を含む)の {日付: [ルール...]}。"""
    out: dict = {}
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        for r in rules:
            for d in expand_rule(r, y, m):
                if start <= d <= end:
                    out.setdefault(d, []).append(r)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def next_dates(rule: dict, after: datetime.date, count: int = 2, months: int = 14) -> list[datetime.date]:
    """after(当日を含む)以降の開催日を count 件。"""
    out = []
    y, m = after.year, after.month
    for _ in range(months):
        out += [d for d in expand_rule(rule, y, m) if d >= after]
        if len(out) >= count:
            break
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out[:count]


def schedule_text(rule: dict) -> str:
    s = rule.get("schedule")
    if not s:
        return ""
    t = s["type"]
    if t == "monthly_days":
        return "毎月" + "・".join(f"{d}日" for d in sorted(set(s["days"])))
    if t == "dates":
        return "発表された日（個別に登録）"
    wd = WEEKDAY_JA[WEEKDAYS.index(s["weekday"])]
    if t == "weekly":
        return f"毎週{wd}曜日"
    return "毎月" + "・".join("最終" if n == -1 else f"第{n}" for n in sorted(set(s["nth"]), key=lambda x: (x == -1, x))) + f"{wd}曜日"


# ---------------------------------------------------------------------------
# カレンダー
# ---------------------------------------------------------------------------

def month_weeks(year: int, month: int) -> list[list[datetime.date]]:
    """日曜始まりの週ごとの日付(前後の月の日を含めて7日ずつ)。"""
    first = datetime.date(year, month, 1)
    start = first - datetime.timedelta(days=(first.weekday() + 1) % 7)  # 直前の日曜
    last = datetime.date(year, month, _days_in_month(year, month))
    weeks, d = [], start
    while d <= last:
        weeks.append([d + datetime.timedelta(days=i) for i in range(7)])
        d += datetime.timedelta(days=7)
    return weeks


def covers_day(ev: dict, day: datetime.date, today: datetime.date) -> bool:
    """イベントがその日(JST 0:00〜24:00)にかかるか。終了日未定のものは、開始日から今日まで(未来の開始なら開始日だけ)。"""
    day_start = at_jst(day)
    day_end = day_start + datetime.timedelta(days=1)
    if ev["_start"] >= day_end:
        return False
    end_x = ev["_end_x"]
    if end_x is None:
        last_day = max(ev["_start"].date(), today)
        return day <= last_day
    return end_x > day_start


def events_on(events: list[dict], day: datetime.date, today: datetime.date) -> list[dict]:
    return [e for e in events if covers_day(e, day, today)]


def week_bars(week: list[datetime.date], events: list[dict], today: datetime.date) -> tuple[list[dict], int]:
    """1週間ぶんの帯。各帯は {event, col_start(1〜7), col_end(排他 2〜8), lane, cont_left, cont_right}。
    (帯のリスト, レーン数)を返す。レーンは重ならないように上から詰める。"""
    cells = []
    for ev in events:
        cols = [i for i, d in enumerate(week) if covers_day(ev, d, today)]
        if not cols:
            continue
        cells.append((cols[0], cols[-1], ev))
    # 開始の早い順・長い順に並べて、入る最初のレーンへ
    cells.sort(key=lambda t: (t[0], -(t[1] - t[0]), t[2]["_start"], t[2]["id"]))
    lane_end: list[int] = []  # レーンごとの最後の列
    bars = []
    for c0, c1, ev in cells:
        lane = next((i for i, e in enumerate(lane_end) if e < c0), None)
        if lane is None:
            lane = len(lane_end)
            lane_end.append(c1)
        else:
            lane_end[lane] = c1
        bars.append({
            "event": ev, "col_start": c0 + 1, "col_end": c1 + 2, "lane": lane,
            "cont_left": c0 == 0 and covers_day(ev, week[0] - datetime.timedelta(days=1), today),
            "cont_right": c1 == 6 and covers_day(ev, week[6] + datetime.timedelta(days=1), today),
        })
    return bars, len(lane_end)


def month_range(today: datetime.date, back: int, forward: int) -> list[tuple[int, int]]:
    """カレンダーページを作る月 [(year, month)]。今月を含む。"""
    out = []
    base = today.year * 12 + today.month - 1
    for k in range(-back, forward + 1):
        v = base + k
        out.append((v // 12, v % 12 + 1))
    return out
