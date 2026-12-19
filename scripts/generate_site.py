#!/usr/bin/env python3
"""data/events/*.json と data/recurring.json から docs/ 一式を生成する静的サイトジェネレータ(セールカレンダーポチ sale.netaful.jp)。

キャンペーンポチ等の骨格(ページ外枠・CSS・広告枠・検索・パンくず・sitemap・robots)を踏襲している。
軸は月間カレンダー: 大型セールの期間の帯と、定例のお得な日(5と0のつく日など)を日付に並べる。
トップ・月別カレンダー(/calendar/YYYY-MM/)・開催中/近日開始の一覧・プラットフォーム別・個別ページ(事実表)・
毎月のお得な日(/daily/)・年間の見通し(/year/)・検索・sitemap・robots・feed.json(ポチフル連携)。

表示するのは事実(イベント名・期間・還元条件の骨格・エントリー要否)と公式ページへのリンクだけ。
説明文・画像・細則の全文は載せない(保存もしていない)。日時の判定はすべて JST。
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sale_common as sc  # noqa: E402
from fileio import atomic_write_text  # noqa: E402

CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
DATA = ROOT / "data"
DOCS = ROOT / "docs"

# ポチシリーズ全体の一覧ページ(ポチフル)へのリンク。関連サイトの直後に1行で出す
SERIES_INDEX_HTML = (
    '<nav class="sites"><span class="lbl">ポチシリーズ一覧：</span>\n'
    '<a href="https://pochi.netaful.jp/">ポチフル</a>\n</nav>'
)


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def has_asset(kind: str) -> str:
    """config の assets[kind] のファイルが docs/assets に置かれていればそのファイル名、無ければ空(アイコンは後から足す)。"""
    name = (CONFIG.get("assets") or {}).get(kind) or ""
    return name if name and (DOCS / "assets" / name).is_file() else ""


def site_url() -> str:
    return CONFIG.get("site_url", "")


def platforms() -> list[dict]:
    return CONFIG.get("platforms") or []


def pf(slug: str) -> dict:
    for p in platforms():
        if p["slug"] == slug:
            return p
    return {"slug": slug, "name": slug, "short": slug, "color": "#555555", "color_dark": "#cccccc", "official_url": ""}


def pf_name(slug: str) -> str:
    return pf(slug)["name"]


PLATFORM_LIST_TEXT_FALLBACK = "Amazon・楽天市場・Yahoo!ショッピング・ヨドバシ"


def platform_list_text() -> str:
    return "・".join(p["name"] for p in platforms()) or PLATFORM_LIST_TEXT_FALLBACK


def event_url(ev: dict) -> str:
    return f"events/{ev['id']}/"


def month_path(y: int, m: int) -> str:
    return f"calendar/{y:04d}-{m:02d}/"


def month_label(y: int, m: int) -> str:
    return f"{y}年{m}月"


# ---------------------------------------------------------------------------
# 表示用の文言
# ---------------------------------------------------------------------------

def period_short(ev: dict, today: datetime.date) -> str:
    """カード用の期間。「12月4日 20:00〜12月11日 1:59」。終了未定は「12月4日 20:00から」。"""
    s = sc.short_datetime(ev["_start"], today)
    if ev["end_at"]:
        e = sc.parse_jst(ev["end_at"])[0]
        return f"{s}〜{sc.short_datetime(e, today)}"
    return f"{s}から"


def period_full(ev: dict) -> str:
    s = sc.jp_datetime(ev["_start"])
    if ev["end_at"]:
        return f"{s}〜{sc.jp_datetime(sc.parse_jst(ev['end_at'])[0])}"
    return f"{s}から(終了日時は公式発表なし)"


def until_text(ev: dict) -> str:
    if ev["end_at"]:
        return f"{sc.jp_datetime(sc.parse_jst(ev['end_at'])[0])}まで"
    return "公式発表が見当たりません"


def entry_text(v) -> str:
    return {True: "必要", False: "不要"}.get(v, "公式ページでご確認ください")


def count_label(ev: dict, st: str, today: datetime.date) -> str:
    if st == "active":
        return sc.left_label(ev, today)
    if st == "upcoming":
        return sc.starts_label(ev, today)
    return ""


# ---------------------------------------------------------------------------
# CSS・広告・共通部品(キャンペーンポチ由来)
# ---------------------------------------------------------------------------

CSS = """
:root {
  --bg: #f6f8f7; --card: #ffffff; --text: #1a1f1e; --muted: #5f6b68;
  --accent: __ACCENT__; --line: #dde4e1;
__PF_VARS_LIGHT__
}
@media (prefers-color-scheme: dark) {
  :root { --bg: #101514; --card: #1a2120; --text: #e6ecea; --muted: #9aa8a4;
    --line: #2f3a38; --accent: #4DB6AC;
__PF_VARS_DARK__ }
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg); color: var(--text);
  font-family: "Hiragino Sans", "Noto Sans JP", sans-serif; line-height: 1.6; }
a { color: inherit; }
header { padding: 24px 16px 12px; max-width: 980px; margin: 0 auto; }
header h1 a { text-decoration: none; font-size: 22px;
  display: inline-flex; align-items: center; gap: 8px; }
header h1 img { width: 44px; height: 44px; }
/* トップ以外ではサイト名をh1にしない(ページごとのh1は1つ)。見た目はh1のときと同じにする */
header .site-title { font-size: 2em; font-weight: 700; }
header .site-title a { text-decoration: none; font-size: 22px;
  display: inline-flex; align-items: center; gap: 8px; }
header .site-title img { width: 44px; height: 44px; }
header p { color: var(--muted); font-size: 13px; margin-top: 4px; }
nav.crumbs { font-size: 12px; color: var(--muted); margin-top: 8px; }
nav.crumbs a { text-decoration: none; color: var(--accent); }
.sites { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; align-items: baseline; }
.sites .lbl { font-size: 12px; color: var(--muted); }
.sites a { font-size: 12px; padding: 3px 10px; border-radius: 999px;
  border: 1px solid var(--line); background: var(--card); text-decoration: none; }
main { max-width: 980px; margin: 0 auto; padding: 8px 16px 48px; }
h2, h1.pt { font-size: 18px; padding-left: 10px; border-left: 4px solid var(--accent); margin: 24px 0 12px; }
.grid { display: grid; gap: 10px; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); }
.item { display: block; background: var(--card); border: 1px solid var(--line);
  border-radius: 10px; padding: 12px; text-decoration: none; }
.item:hover { border-color: var(--accent); }
.item .badge { display: inline-block; font-size: 10px; font-weight: 700; color: #fff;
  border-radius: 4px; padding: 1px 6px; margin-bottom: 6px; }
.item .st { display: inline-block; font-size: 10px; border-radius: 4px; padding: 0 6px; margin-left: 6px;
  border: 1px solid var(--line); color: var(--muted); }
.item .st-on { color: var(--accent); border-color: var(--accent); }
.item[data-state="ended"] { opacity: .82; }
.item .t { font-size: 14px; font-weight: 600; display: -webkit-box;
  -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 2.6em; }
.item .meta { font-size: 11px; color: var(--muted); margin-top: 4px; }
.item .cat { display: inline-block; font-size: 10px; border-radius: 4px; padding: 0 6px; margin-left: 6px;
  border: 1px solid var(--line); color: var(--muted); }
.item .st-up { color: var(--muted); }
.item .left { color: var(--accent); font-weight: 700; }
.item .benefit { margin-top: 6px; font-size: 13px; min-height: 1.4em; }
.monthlist { display: flex; flex-direction: column; gap: 6px; margin-top: 12px; }
.monthlist a { text-decoration: none; padding: 10px 14px; background: var(--card);
  border: 1px solid var(--line); border-radius: 8px; font-size: 14px; }
.monthlist a:hover { border-color: var(--accent); }
.monthlist .n { color: var(--muted); font-size: 12px; margin-left: 8px; }
.chainlist { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 8px; }
.chainlist a { text-decoration: none; padding: 8px 16px; border-radius: 999px;
  border: 1px solid var(--line); background: var(--card); font-size: 13px; }
.detail { background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 20px; margin-top: 12px; }
.detail h1 { font-size: 20px; margin-bottom: 8px; }
.chain-badge { display: inline-block; font-size: 11px; font-weight: 700; color: #fff;
  border-radius: 4px; padding: 2px 8px; }
.detail table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }
.detail table th, .detail table td { border-bottom: 1px solid var(--line); text-align: left;
  padding: 6px 4px; }
.detail table th { color: var(--muted); font-weight: 500; width: 34%; }
.detail table.facts { max-width: 560px; margin-bottom: 4px; }
.detail h2 { margin: 16px 0 0; font-size: 14px; padding: 0; border: 0; }
.detail .note { font-size: 12px; color: var(--muted); margin-top: 6px; }
.detail td a, .linkrow a { color: var(--accent); }
.linkrow { margin: 10px 0; font-size: 13px; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin: 8px 0; }
.tags span { font-size: 11px; border: 1px solid var(--line); border-radius: 4px; padding: 1px 6px; }
.searchbox { margin: 16px 0; }
.searchbox input { width: 100%; font-size: 14px; padding: 10px 12px; border-radius: 8px;
  border: 1px solid var(--line); background: var(--card); color: var(--text); font-family: inherit; }
footer { max-width: 980px; margin: 0 auto; padding: 16px; color: var(--muted); font-size: 12px;
  border-top: 1px solid var(--line); }
.about { max-width: 980px; margin: 40px auto 0; padding: 20px 16px 0; border-top: 1px solid var(--line);
  color: var(--muted); font-size: 13px; line-height: 1.9; }
.about h2 { font-size: 14px; border-left-width: 3px; margin-bottom: 8px; color: var(--text); }
.about p { margin-top: 8px; }
.empty { color: var(--muted); font-size: 14px; padding: 12px 0; }
/* 手動のAdSense広告枠(Auto adsは使わない)。設定が空の間は何も出力しない */
.ad-slot { width: 100%; max-width: 960px; margin: 16px auto; background: var(--card);
  border: 1px solid var(--line); border-radius: 10px; padding: 12px; text-align: center; }
.ad-slot:has(ins[data-ad-status="unfilled"]) { display: none; }
.grid > .ad-slot { max-width: none; margin: 0; }
/* 月間カレンダー: 広い画面は週ごとのグリッド+期間の帯、狭い画面は日ごとの縦リスト */
.cal-nav { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 8px 0; font-size: 13px; white-space: nowrap; }
.cal-nav a, .cal-nav span.off { text-decoration: none; padding: 6px 12px; border-radius: 999px;
  border: 1px solid var(--line); background: var(--card); }
.cal-nav span.off { color: var(--muted); opacity: .5; }
.cal-nav .cur { font-weight: 700; font-size: 15px; }
.cal-grid { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: var(--card); }
.cal-head { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); text-align: center;
  font-size: 12px; color: var(--muted); border-bottom: 1px solid var(--line); padding: 4px 0; }
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); border-bottom: 1px solid var(--line); }
.week:last-child { border-bottom: 0; }
.bgcell { border-right: 1px solid var(--line); min-height: 88px; }
.bgcell.c7 { border-right: 0; }
.bgcell.out { background: var(--bg); }
.bgcell.today { box-shadow: inset 0 0 0 2px var(--accent); }
.dnum { padding: 2px 6px; font-size: 12px; z-index: 1; pointer-events: none; }
.dnum.out { color: var(--muted); opacity: .6; }
.dnum.sun { color: #c62828; } .dnum.sat { color: #1565c0; }
.dnum.today b { background: var(--accent); color: #fff; border-radius: 999px; padding: 0 6px; }
.bar { z-index: 1; font-size: 11px; line-height: 1.7; color: #fff; text-decoration: none; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; margin: 1px 3px; padding: 0 6px; border-radius: 4px; }
.bar.cl { margin-left: 0; border-top-left-radius: 0; border-bottom-left-radius: 0; }
.bar.cr { margin-right: 0; border-top-right-radius: 0; border-bottom-right-radius: 0; }
.bar:hover { filter: brightness(1.12); }
.rbs { z-index: 1; display: flex; flex-direction: column; gap: 2px; padding: 2px 3px 4px; align-self: start; min-width: 0; }
.rb { display: block; font-size: 10px; line-height: 1.5; text-decoration: none; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; border-left: 3px solid var(--rc, var(--accent)); padding: 0 4px; background: var(--bg); border-radius: 0 3px 3px 0; }
.rb:hover { background: var(--line); }
.cal-legend { display: flex; gap: 12px; flex-wrap: wrap; margin: 8px 0; font-size: 12px; color: var(--muted); }
.cal-legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }
.cal-m { display: none; }
.mgrid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 3px; }
.mdow { text-align: center; font-size: 11px; font-weight: 700; color: var(--muted); padding: 2px 0; }
.mdow.sun, .mc.sun .mn { color: #c62828; } .mdow.sat, .mc.sat .mn { color: #1565c0; }
.mc { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; min-width: 0; min-height: 60px; padding: 3px;
  background: var(--card); border: 1px solid var(--line); border-radius: 8px; font: inherit; color: var(--text); cursor: pointer; text-align: left; }
.mc.out { background: transparent; border-color: transparent; cursor: default; opacity: .45; min-height: 30px; }
.mc .mn { font-size: 12px; font-weight: 700; line-height: 1.2; }
.mc .mt { font-size: 9px; font-weight: 700; color: var(--accent); line-height: 1; }
.mc.today { border: 2px solid var(--accent); padding: 2px; }
.mc[aria-pressed="true"] { background: color-mix(in srgb, var(--accent) 14%, var(--card)); }
.mc:focus-visible { outline: 3px solid var(--accent); outline-offset: 1px; }
.mks { display: flex; flex-wrap: wrap; gap: 2px; }
.mk { display: inline-block; min-width: 14px; height: 14px; padding: 0 2px; border-radius: 3px; font-size: 9px; font-weight: 700;
  line-height: 14px; text-align: center; color: #fff; }
.mmore { font-size: 9px; color: var(--muted); line-height: 1.1; }
.dpanels { margin-top: 10px; background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; }
.dp-title { font-size: 12px; color: var(--muted); font-weight: 500; margin-bottom: 4px; }
.dp[hidden] { display: none; }
.dp-h { font-weight: 700; font-size: 15px; margin-bottom: 6px; }
.dp ul { list-style: none; }
.dp li { padding: 8px 0; border-top: 1px solid var(--line); font-size: 14px; }
.dp li a { font-weight: 700; text-decoration: none; margin-left: 6px; color: var(--text); }
.dp li a:hover { text-decoration: underline; }
.dp .pb { font-size: 10px; font-weight: 700; color: #fff; border-radius: 4px; padding: 1px 6px; }
.dp-sub { font-size: 12px; color: var(--muted); }
.narrow-only { display: none; }
@media (max-width: 720px) {
  /* 月送り: 「2026年12月」が途中で折り返さないように詰める */
  .cal-nav { gap: 4px; font-size: 12px; }
  .cal-nav a, .cal-nav span.off { padding: 6px 7px; }
  .cal-nav .cur { font-size: 14px; }
  .cal-grid, .wide-only { display: none; }
  .cal-m, .narrow-only { display: block; }
}
@media (max-width: 350px) { .cal-nav a, .cal-nav span.off { white-space: normal; } }  /* 320px幅は前後の月だけ折り返す */
.dailytable { width: 100%; border-collapse: collapse; font-size: 13px; background: var(--card);
  border: 1px solid var(--line); border-radius: 10px; }
.dailytable th, .dailytable td { border-bottom: 1px solid var(--line); text-align: left; padding: 8px 10px; vertical-align: top; }
.dailytable th { color: var(--muted); font-weight: 500; font-size: 12px; }
.yearlist { list-style: none; }
.yearlist li { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; padding: 6px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.yearlist .pb { font-size: 10px; font-weight: 700; color: #fff; border-radius: 4px; padding: 0 6px; }
.yearlist .m { color: var(--muted); font-size: 12px; }
"""


def build_css() -> str:
    accent = CONFIG.get("site_accent") or "#00695C"
    accent_dark = CONFIG.get("site_accent_dark") or "#4DB6AC"
    light = "\n".join(f"  --p-{p['slug']}: {p['color']};" for p in platforms())
    dark = "\n".join(f"    --p-{p['slug']}: {p.get('color_dark') or p['color']};" for p in platforms())
    css = CSS.replace("__ACCENT__", accent).replace("__PF_VARS_LIGHT__", light).replace("__PF_VARS_DARK__", dark)
    css = css.replace("--accent: #4DB6AC;", f"--accent: {accent_dark};")  # ダークモードのアクセント色
    per = "".join(
        f'.item[data-platform="{p["slug"]}"] .badge, .bar[data-platform="{p["slug"]}"], '
        f'.dp .pb[data-platform="{p["slug"]}"], .mk[data-platform="{p["slug"]}"], .yearlist .pb[data-platform="{p["slug"]}"], '
        f'.chain-badge[data-platform="{p["slug"]}"] {{ background: var(--p-{p["slug"]}); }}\n'
        f'.rb[data-platform="{p["slug"]}"] {{ --rc: var(--p-{p["slug"]}); }}\n'
        f'.cal-legend i[data-platform="{p["slug"]}"] {{ background: var(--p-{p["slug"]}); }}\n'
        for p in platforms())
    dark_text = ("@media (prefers-color-scheme: dark) { .item .badge, .chain-badge, .bar, .dp .pb, .mk, .yearlist .pb "
                 "{ color: #101514; } .dnum.today b { color: #101514; } }\n")
    return css + per + dark_text


ADS_EVERY = 12
ADS_MAX_PER_GRID = 3


def render_ad_slot() -> str:
    """手動設置のディスプレイ広告ユニット。adsense_client_id / adsense_ad_slot のどちらかが未設定なら何も出さない。"""
    ad_slot = CONFIG.get("adsense_ad_slot", "")
    adsense_id = CONFIG.get("adsense_client_id", "")
    if not ad_slot or not adsense_id:
        return ""
    return f"""<div class="ad-slot">
<ins class="adsbygoogle"
     style="display:block"
     data-ad-client="{esc(adsense_id)}"
     data-ad-slot="{esc(ad_slot)}"
     data-ad-format="rectangle"
     data-full-width-responsive="true"></ins>
</div>"""


# 広告のpush(AdSenseへ読み込みを依頼する)をまとめて行う。隠れている枠は幅0で失敗するので対象から外す
AD_JS = """
<script>
function syncAds() {
  document.querySelectorAll("ins[data-ad-slot]").forEach(function (ins) {
    if (ins.dataset.pushed) return;
    if (ins.offsetParent === null) {
      ins.classList.remove("adsbygoogle");
      return;
    }
    ins.classList.add("adsbygoogle");
    ins.dataset.pushed = "1";
    (window.adsbygoogle = window.adsbygoogle || []).push({});
  });
}
syncAds();
</script>
"""


def updated_label(now: datetime.datetime) -> str:
    """トップの「最終更新: 2026年12月9日 07:37」(日本時間)。トップページだけに出す。"""
    return f"最終更新: {now.strftime('%Y年%m月%d日 %H:%M')}"


def disclosure_text() -> str:
    """広告・解析の開示文(実際に使っているものだけ書く)。広告あり版が基本。"""
    ads = bool(CONFIG.get("adsense_client_id"))
    ga = bool(CONFIG.get("ga_measurement_id"))
    if ads and ga:
        return "当サイトはGoogle AdSenseを掲載し、Googleアナリティクスを使っています。いずれもCookieを使うことがあります。"
    if ads:
        return "当サイトはGoogle AdSenseを掲載しています。Cookieを使うことがあります。"
    if ga:
        return "当サイトはアクセス解析（Googleアナリティクス）を使っています。Cookieを使うことがあります。"
    return ""


def page_shell(title: str, description: str, body: str, canonical: str, extra_head: str = "",
               header_ad: bool = False, header_note: str = "", is_top: bool = False) -> str:
    site_url_ = site_url()
    page_title = (f'{esc(title)}｜{esc(CONFIG["site_title"])}' if title != CONFIG["site_title"]
                  else esc(CONFIG.get("top_title") or title))

    ga_id = CONFIG.get("ga_measurement_id")
    ga_tag = ""
    if ga_id:  # 未発行(空)の間はタグを出さない
        ga_tag = (
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={esc(ga_id)}"></script>\n'
            "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
            f"gtag('js',new Date());gtag('config','{esc(ga_id)}');</script>"
        )

    adsense_id = CONFIG.get("adsense_client_id", "")
    adsense_tag = (
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/'
        f'adsbygoogle.js?client={esc(adsense_id)}" crossorigin="anonymous"></script>'
        if adsense_id else ""
    )
    header_ad_html = render_ad_slot() if header_ad else ""
    ad_js = AD_JS if adsense_id and CONFIG.get("adsense_ad_slot") else ""
    live_js = LIVE_JS if "data-sale-start=" in body else ""

    # アイコンは未作成でよい(画像が置かれていなければ何も出さない。ファイル名は config の assets)
    logo = has_asset("logo")
    logo_img = f'<img src="/assets/{esc(logo)}" alt="" width="44" height="44">' if logo else ""
    icon_tags = []
    if has_asset("favicon"):
        icon_tags.append(f'<link rel="icon" type="image/png" sizes="96x96" href="/assets/{esc(has_asset("favicon"))}">')
    if has_asset("apple_touch_icon"):
        icon_tags.append(f'<link rel="apple-touch-icon" href="/assets/{esc(has_asset("apple_touch_icon"))}">')
    ogp_tags = []
    if has_asset("ogp"):
        ogp_tags = [
            f'<meta property="og:image" content="{esc(site_url_)}assets/{esc(has_asset("ogp"))}">',
            '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]

    related = CONFIG.get("related_sites") or []
    links = "\n".join(
        f'<a href="{esc(s["url"])}">{esc(s["name"])}'
        + (f'<span class="lbl"> {esc(s["desc"])}</span>' if s.get("desc") else "")
        + "</a>"
        for s in related
    )
    related_html = f'<nav class="sites"><span class="lbl">関連サイト</span>\n{links}\n</nav>' if related else ""
    disclosure = disclosure_text()
    disclosure_line = disclosure + "\n" if disclosure else ""

    site_name = f'<a href="/">{logo_img}{esc(CONFIG["site_title"])}</a>'
    site_head = f"<h1>{site_name}</h1>" if is_top else f'<div class="site-title">{site_name}</div>'

    out = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{page_title}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
{ga_tag}
{adsense_tag}
{chr(10).join(icon_tags)}
<meta property="og:type" content="website">
<meta property="og:title" content="{page_title}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:site_name" content="{esc(CONFIG['site_title'])}">
<meta property="og:locale" content="ja_JP">
{chr(10).join(ogp_tags)}
<style>{build_css()}</style>
{extra_head}
</head>
<body>
<header>
{site_head}
<p>{esc(CONFIG["site_description"])}{(" ｜ " + esc(header_note)) if header_note else ""}</p>
</header>
{header_ad_html}
<main>
{body}
</main>
<footer>
掲載の期間・内容は記録した時点のものです。開催期間・還元条件・エントリーの要否は変更されることがあります。最新の状況は各社公式サイトでご確認ください。
当サイトは{esc(platform_list_text())}各社とは関係のない非公式サイトです。
{disclosure_line}｜ <a href="/calendar/">月間カレンダー</a> ｜ <a href="/daily/">毎月のお得な日</a> ｜ <a href="/year/">年間の見通し</a> ｜ <a href="/platforms/">プラットフォーム別</a>
{related_html}
{SERIES_INDEX_HTML}
</footer>
{ad_js}
{live_js}
</body>
</html>
"""
    if adsense_id:
        # AdSenseのvignette(全画面)広告をサブドメイン単位で無効化できないため、リンクごとにdata-google-vignette="false"を付ける
        out = re.sub(r'<a (?![^>]*data-google-vignette)', '<a data-google-vignette="false" ', out)
    return out


def breadcrumb_ld(crumbs: list[tuple[str, str]]) -> str:
    """BreadcrumbList の JSON-LD(script要素)。crumbs は (名前, 絶対URL) の並び。"""
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(crumbs, 1)
        ],
    }
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>")


def breadcrumb_nav(crumbs: list[tuple[str, str]]) -> str:
    """見えるパンくず。末尾(現在のページ)はリンクにしない。"""
    base = site_url()
    parts = []
    for name, url in crumbs[:-1]:
        href = url[len(base):] if base and url.startswith(base) else url
        parts.append(f'<a href="/{esc(href.lstrip("/"))}">{esc(name)}</a>')
    if crumbs:
        parts.append(f'<span aria-current="page">{esc(crumbs[-1][0])}</span>')
    return '<nav class="crumbs" aria-label="パンくずリスト">' + " &gt; ".join(parts) + "</nav>"


def link_html(label: str, url) -> str:
    if not url:
        return esc(label)
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(label)}</a>'


def top_crumbs(label: str, path: str) -> list:
    return [("トップ", site_url()), (label, site_url() + path)]


# ---------------------------------------------------------------------------
# 閲覧時の状態補正(生成は1日1回なので、状態ラベルと「あと何日」だけブラウザで計算し直す)
# ---------------------------------------------------------------------------

# 判定規則は sale_common.status_of / left_label / starts_label と同じ(開始時刻ちょうどで開催中、
# 終了の直後の瞬間(排他的)ちょうどで終了)。HTML の data-sale-start / data-sale-end に、Python 側で
# 計算済みの開始時刻と終了の直後の瞬間(1:59規則反映済み。終了日未定は空)を入れ、JS は読むだけ。
# 境界値の表は tests/fixtures/state_cases.json で Python と JS が共有する。JS が動かなければ静的表示のまま。
# 一覧の区分け(開催中/近日開始の節)・カレンダーの帯は生成時点のまま(ここでは組み替えない)。
LIVE_JS_BODY = """
(function () {
  var JST_MS = 9 * 3600 * 1000, DAY_MS = 86400000;
  var LABEL = __LABELS__;
  function dayNo(ms) { return Math.floor((ms + JST_MS) / DAY_MS); }  // JSTの暦日の通し番号
  // startMs: 開始(この瞬間から開催中) / endXMs: 終了の直後の瞬間(この瞬間から終了。未定は null)
  function calc(startMs, endXMs, nowMs) {
    var state = nowMs < startMs ? 'upcoming' : ((endXMs !== null && nowMs >= endXMs) ? 'ended' : 'active');
    var today = dayNo(nowMs), count = '', n;
    if (state === 'active' && endXMs !== null) {
      n = dayNo(endXMs - 1000) - today;  // 最後に開催している日(終了の1秒前のJST日付)
      if (n >= 0) count = n === 0 ? '本日まで' : 'あと' + n + '日';
    } else if (state === 'upcoming') {
      n = dayNo(startMs) - today;
      if (n >= 0) count = n === 0 ? '本日開始' : (n === 1 ? '明日開始' : n + '日後に開始');
    }
    return { state: state, count: count };
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { calc: calc, LABEL: LABEL };
  if (typeof document === 'undefined') return;
  var nowMs = Date.now();
  document.querySelectorAll('[data-sale-start]').forEach(function (el) {
    var start = Date.parse(el.getAttribute('data-sale-start'));
    var endAttr = el.getAttribute('data-sale-end');
    var end = endAttr ? Date.parse(endAttr) : null;
    if (isNaN(start) || (end !== null && isNaN(end))) return;
    var r = calc(start, end, nowMs);
    el.setAttribute('data-state', r.state);
    el.querySelectorAll('[data-sale-state]').forEach(function (s) {
      s.textContent = LABEL[r.state];
      if (s.classList.contains('st')) {
        s.classList.remove('st-on', 'st-up');
        if (r.state === 'active') s.classList.add('st-on');
        if (r.state === 'upcoming') s.classList.add('st-up');
      }
    });
    var wrap = el.querySelector('[data-sale-count-wrap]');
    var cnt = el.querySelector('[data-sale-count]');
    if (wrap && cnt) {
      cnt.textContent = r.count;
      wrap.hidden = !r.count;
    }
    var head = el.querySelector('[data-sale-count-label]');
    if (head) head.textContent = r.state === 'active' ? 'あと何日' : '開始まで';
  });
})();
""".replace("__LABELS__", json.dumps(sc.STATE_LABEL, ensure_ascii=False))

LIVE_JS = "<script>" + LIVE_JS_BODY + "</script>"


def live_attrs(ev: dict) -> str:
    """閲覧時の補正用に、開始時刻と終了の直後の瞬間(JST ISO 8601。終了日未定は空)を data 属性にする。"""
    end_x = ev["_end_x"].isoformat() if ev["_end_x"] is not None else ""
    return f' data-sale-start="{esc(ev["_start"].isoformat())}" data-sale-end="{esc(end_x)}"'


# ---------------------------------------------------------------------------
# カード・一覧
# ---------------------------------------------------------------------------

def render_card(ev: dict, now: datetime.datetime, today: datetime.date) -> str:
    st = sc.status_of(ev, now)
    st_cls = {"active": "st st-on", "upcoming": "st st-up", "ended": "st"}[st]
    cnt = count_label(ev, st, today)
    # 日数表示は閲覧時にJSが書き換える(空でも枠は出し、hidden にしておく)
    count_html = (f'<span data-sale-count-wrap{"" if cnt else " hidden"}>・'
                  f'<span class="left" data-sale-count>{esc(cnt)}</span></span>')
    meta = esc(period_short(ev, today)) + count_html
    benefit = f'<div class="benefit">{esc(ev["benefit"])}</div>' if ev["benefit"] else '<div class="benefit"></div>'
    return f"""<a class="item" href="/{esc(event_url(ev))}" data-platform="{esc(ev['platform'])}" data-state="{st}"{live_attrs(ev)}>
  <div class="badge">{esc(pf(ev['platform'])['short'])}</div><span class="{st_cls}" data-sale-state>{esc(sc.STATE_LABEL[st])}</span><span class="cat">{esc(sc.KINDS[ev['kind']])}</span>
  <div class="t">{esc(ev['title'])}</div>
  {benefit}
  <div class="meta">{meta}</div>
</a>"""


def render_grid(events: list, now: datetime.datetime, today: datetime.date) -> str:
    """カードの並び。広告枠は ADS_EVERY 枚ごとに(1ページ ADS_MAX_PER_GRID 個まで)サーバー側で差し込む。"""
    parts, ads = [], 0
    for i, ev in enumerate(events):
        if i and i % ADS_EVERY == 0 and ads < ADS_MAX_PER_GRID:
            slot = render_ad_slot()
            if slot:
                parts.append(slot)
                ads += 1
        parts.append(render_card(ev, now, today))
    return '<div class="grid">\n' + "\n".join(parts) + "\n</div>"


def section(heading: str, events: list, now: datetime.datetime, today: datetime.date, empty: str = "") -> str:
    if not events:
        return f"<h2>{esc(heading)}</h2>\n<p class='empty'>{esc(empty)}</p>" if empty else ""
    return f"<h2>{esc(heading)} ({len(events)}件)</h2>\n{render_grid(events, now, today)}"


def list_page(title: str, h1: str, description: str, canonical: str, crumbs, sections_html: str, lead: str = "") -> str:
    nav = breadcrumb_nav(crumbs)
    lead_html = f"<p class='empty'>{esc(lead)}</p>" if lead else ""
    body = f"<h1 class=\"pt\">{esc(h1)}</h1>\n{nav}\n{lead_html}\n{sections_html}"
    return page_shell(title, description, body, canonical, extra_head=breadcrumb_ld(crumbs), header_ad=True)


SEARCH_JS = """
<script>
(function () {
  var box = document.getElementById('search-input');
  var results = document.getElementById('search-results');
  if (!box || !results) return;
  var index = null;
  function esc(v) {
    return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function safeUrl(u) {
    u = String(u == null ? '' : u);
    return (/^\\/(?!\\/)/.test(u)) ? u : '#';
  }
  box.addEventListener('input', function () {
    var q = box.value.trim();
    if (!q) { results.innerHTML = ''; return; }
    function render() {
      var lower = q.toLowerCase();
      var hits = index.filter(function (it) {
        return (it.n + ' ' + it.pn + ' ' + (it.b || '')).toLowerCase().indexOf(lower) !== -1;
      }).slice(0, 50);
      results.innerHTML = hits.map(function (it) {
        return '<a class="item" data-platform="' + esc(it.p) + '" href="' + esc(safeUrl(it.u)) + '">' +
          '<div class="badge">' + esc(it.pn) + '</div><div class="t">' + esc(it.n) +
          '</div><div class="benefit">' + esc(it.b || '') + '</div><div class="meta">' + esc(it.d || '') + (it.s === 'ended' ? '　終了' : '') + '</div></a>';
      }).join('');
    }
    if (index) { render(); return; }
    fetch('/search-index.json').then(function (r) { return r.json(); }).then(function (data) {
      index = data; render();
    });
  });
})();
</script>
"""


def build_search_index(events: list, rules: list, now: datetime.datetime, today: datetime.date) -> list:
    out = []
    for ev in events:
        out.append({"n": ev["title"], "u": "/" + event_url(ev), "p": ev["platform"], "pn": pf(ev["platform"])["short"],
                    "b": ev["benefit"], "d": period_short(ev, today), "s": sc.status_of(ev, now), "t": "event"})
    for r in rules:
        if not r["schedule"]:
            continue
        out.append({"n": r["title"], "u": f"/daily/#{r['id']}", "p": r["platform"], "pn": pf(r["platform"])["short"],
                    "b": r["benefit"], "d": sc.schedule_text(r), "s": "active", "t": "rule"})
    return out


def render_search_box() -> str:
    return """<div class="searchbox"><input id="search-input" type="search"
placeholder="セール名・プラットフォーム名で検索（例: スーパーSALE、5のつく日、Amazon）"></div>
<div class="grid" id="search-results"></div>"""


def render_about() -> str:
    about = CONFIG.get("about") or []
    if not about:
        return ""
    paras = "\n".join(f"<p>{esc(x)}</p>" for x in about)
    return f'<section class="about"><h2>{esc(CONFIG["site_title"])}について</h2>\n{paras}\n</section>'


# ---------------------------------------------------------------------------
# 月間カレンダー
# ---------------------------------------------------------------------------

def _bar_title(ev: dict, today: datetime.date) -> str:
    return f"{ev['title']}（{pf(ev['platform'])['short']}）{period_short(ev, today)}"


def render_calendar(year: int, month: int, events: list, rules: list, today: datetime.date) -> str:
    """月間カレンダー本体(広い画面用のグリッド + 狭い画面用の日ごとの縦リスト)。"""
    weeks = sc.month_weeks(year, month)
    first, last = weeks[0][0], weeks[-1][-1]
    by_date = sc.rule_dates_in_range([r for r in rules if r["schedule"]], first, last)

    head = '<div class="cal-head">' + "".join(f"<div>{c}</div>" for c in sc.WEEKDAY_JA[6:] + sc.WEEKDAY_JA[:6]) + "</div>"
    rows = []
    for week in weeks:
        bars, lanes = sc.week_bars(week, events, today)
        n_rows = lanes + 2
        parts = [f'<div class="week" style="grid-template-rows:auto repeat({lanes},22px) auto">']
        for i, d in enumerate(week):
            cls = ["bgcell", f"c{i + 1}"]
            if d.month != month:
                cls.append("out")
            if d == today:
                cls.append("today")
            parts.append(f'<div class="{" ".join(cls)}" style="grid-column:{i + 1};grid-row:1 / span {n_rows}"></div>')
        for i, d in enumerate(week):
            dc = ["dnum"]
            if d.month != month:
                dc.append("out")
            if i == 0:
                dc.append("sun")
            if i == 6:
                dc.append("sat")
            if d == today:
                dc.append("today")
            num = f"<b>{d.day}</b>" if d == today else str(d.day)
            parts.append(f'<div class="{" ".join(dc)}" style="grid-column:{i + 1};grid-row:1">{num}</div>')
        for b in bars:
            ev = b["event"]
            cls = "bar" + (" cl" if b["cont_left"] else "") + (" cr" if b["cont_right"] else "")
            parts.append(
                f'<a class="{cls}" data-platform="{esc(ev["platform"])}" href="/{esc(event_url(ev))}" '
                f'title="{esc(_bar_title(ev, today))}" '
                f'style="grid-column:{b["col_start"]} / {b["col_end"]};grid-row:{b["lane"] + 2}">{esc(ev["title"])}</a>')
        for i, d in enumerate(week):
            rs = by_date.get(d, [])
            if not rs:
                continue
            chips = "".join(
                f'<a class="rb" data-platform="{esc(r["platform"])}" href="/daily/#{esc(r["id"])}" '
                f'title="{esc(pf(r["platform"])["name"] + " " + r["title"] + (" " + r["benefit"] if r["benefit"] else ""))}">'
                f'{esc(pf(r["platform"])["short"])} {esc(r["title"])}</a>' for r in rs)
            parts.append(f'<div class="rbs" style="grid-column:{i + 1};grid-row:{n_rows}">{chips}</div>')
        parts.append("</div>")
        rows.append("\n".join(parts))
    grid = f'<div class="cal-grid" role="group" aria-label="{esc(month_label(year, month))}の月間カレンダー">\n{head}\n' + "\n".join(rows) + "\n</div>"

    mobile = render_mobile_calendar(year, month, weeks, events, by_date, today)
    legend = ('<div class="cal-legend">' + "".join(
        f'<span><i data-platform="{esc(p["slug"])}"></i>{esc(p["name"])}</span>' for p in platforms())
        + "<span class=\"wide-only\">帯＝大型セールの期間 ／ 左の線つきの小さな札＝毎月のお得な日</span>"
        + "<span class=\"narrow-only\">印＝その日にかかるセール・お得な日（タップで詳細）</span></div>")
    return grid + "\n" + mobile + "\n" + legend


MARKS_PER_CELL = 3


def day_entries(d: datetime.date, events: list, by_date: dict, today: datetime.date) -> list:
    """その日の (種別, 対象) の並び。種別は "event" / "rule"。大型セールが先。"""
    return [("event", e) for e in sc.events_on(events, d, today)] + [("rule", r) for r in by_date.get(d, [])]


def pf_mark(slug: str) -> str:
    p = pf(slug)
    return p.get("mark") or p["short"][:1]


def _event_period_line(ev: dict) -> str:
    """詳細パネル用「期間：12/4(金) 20:00 〜 12/11(金) 1:59」。"""
    def f(dt):
        return f"{dt.month}/{dt.day}({sc.WEEKDAY_JA[dt.weekday()]}) {sc.hm(dt)}"
    if ev["end_at"]:
        return f"{f(ev['_start'])} 〜 {f(sc.parse_jst(ev['end_at'])[0])}"
    return f"{f(ev['_start'])} 〜（終了日時は公式発表なし）"


def render_day_panel(d: datetime.date, entries: list, today: datetime.date, hidden: bool) -> str:
    tag = "（今日）" if d == today else ""
    items = []
    for kind, o in entries:
        badge = f'<span class="pb" data-platform="{esc(o["platform"])}">{esc(pf(o["platform"])["short"])}</span>'
        if kind == "event":
            ben = f'<div class="dp-sub">{esc(o["benefit"])}</div>' if o["benefit"] else ""
            items.append(f'<li>{badge}<a href="/{esc(event_url(o))}">{esc(o["title"])}</a>'
                         f'<div class="dp-sub">期間：{esc(_event_period_line(o))}</div>{ben}</li>')
        else:
            bits = " ／ ".join(x for x in (sc.schedule_text(o), o["hours"], o["benefit"]) if x)
            items.append(f'<li>{badge}<a href="/daily/#{esc(o["id"])}">{esc(o["title"])}</a>'
                         f'<span class="dp-sub"> 毎月のお得な日</span><div class="dp-sub">{esc(bits)}</div></li>')
    body = ("<ul>" + "".join(items) + "</ul>") if items else '<p class="dp-sub">この日に記録している予定はありません。</p>'
    return (f'<div class="dp" id="dp-{d.isoformat()}"{" hidden" if hidden else ""}>'
            f'<div class="dp-h">{esc(sc.jp_date(d))}{tag}</div>{body}</div>')


MOBILE_JS = """
<script>
(function () {
  document.querySelectorAll('.cal-m').forEach(function (cal) {
    var cells = cal.querySelectorAll('.mc');
    var panels = cal.querySelectorAll('.dp');
    cells.forEach(function (c) {
      c.addEventListener('click', function () {
        var id = 'dp-' + c.getAttribute('data-date');
        panels.forEach(function (p) { p.hidden = (p.id !== id); });
        cells.forEach(function (x) { x.setAttribute('aria-pressed', x === c ? 'true' : 'false'); });
      });
    });
  });
})();
</script>
"""


def render_mobile_calendar(year: int, month: int, weeks: list, events: list, by_date: dict, today: datetime.date) -> str:
    """狭い画面用: 7列のマス目(日付+プラットフォーム色の小さな印)と、選んだ日の詳細パネル。
    パネルは月の全日ぶんを出し、初期表示以外は hidden(JSで切り替え。JS無しでも初期の日は見える)。"""
    first_day = datetime.date(year, month, 1)
    days = [first_day + datetime.timedelta(days=i) for i in range((weeks[-1][-1] - first_day).days + 1)]
    in_month = [d for d in days if d.month == month]
    if today.year == year and today.month == month:
        init = today
    else:
        init = next((d for d in in_month if day_entries(d, events, by_date, today)), first_day)
    dow = "".join(f'<div class="mdow {"sun" if i == 0 else "sat" if i == 6 else ""}">{c}</div>'
                  for i, c in enumerate(sc.WEEKDAY_JA[6:] + sc.WEEKDAY_JA[:6]))
    cells, panels = [], []
    for w in weeks:
        for i, d in enumerate(w):
            ents = day_entries(d, events, by_date, today)
            if d.month != month:
                cells.append(f'<div class="mc out" aria-hidden="true"><span class="mn">{d.day}</span></div>')
                continue
            shown = ents[:MARKS_PER_CELL]   # 1件につき印1つ(プラットフォーム色)。入りきらない分は「ほか n件」
            marks = "".join(f'<span class="mk" data-platform="{esc(o["platform"])}">{esc(pf_mark(o["platform"]))}</span>'
                            for _, o in shown)
            more = len(ents) - len(shown)
            more_html = f'<span class="mmore">ほか{more}件</span>' if more > 0 else ""
            cls = ["mc"] + (["today"] if d == today else []) + ([] if i not in (0, 6) else ["sun" if i == 0 else "sat"])
            tg = '<span class="mt">今日</span>' if d == today else ""
            label = f"{d.month}月{d.day}日" + (f"、{len(ents)}件" if ents else "、予定なし") + ("、今日" if d == today else "")
            cells.append(f'<button type="button" class="{" ".join(cls)}" data-date="{d.isoformat()}" '
                         f'aria-pressed="{"true" if d == init else "false"}" aria-label="{esc(label)}">'
                         f'<span class="mn">{d.day}</span>{tg}<span class="mks">{marks}</span>{more_html}</button>')
            panels.append(render_day_panel(d, ents, today, hidden=(d != init)))
    return ('<div class="cal-m" role="group" aria-label="' + esc(month_label(year, month)) + 'の月間カレンダー（スマホ表示）">'
            f'<div class="mgrid">{dow}{"".join(cells)}</div>'
            f'<div class="dpanels" aria-live="polite"><h3 class="dp-title">選んだ日の詳細</h3>{"".join(panels)}</div></div>\n{MOBILE_JS}')


def render_month_nav(year: int, month: int, valid_months: list) -> str:
    idx = valid_months.index((year, month)) if (year, month) in valid_months else -1
    prev = valid_months[idx - 1] if idx > 0 else None
    nxt = valid_months[idx + 1] if 0 <= idx < len(valid_months) - 1 else None

    def link(ym, label, rel):
        if ym is None:
            return f'<span class="off">{esc(label)}</span>'
        return f'<a rel="{rel}" href="/{esc(month_path(*ym))}">{esc(label)}</a>'

    return (f'<div class="cal-nav">{link(prev, "← " + month_label(*prev) if prev else "← 前月", "prev")}'
            f'<span class="cur">{esc(month_label(year, month))}</span>'
            f'{link(nxt, month_label(*nxt) + " →" if nxt else "翌月 →", "next")}</div>')


def month_summary(events: list, rules: list, year: int, month: int, today: datetime.date) -> tuple[list, int]:
    """その月にかかる大型イベントと、定例のお得な日の延べ日数。"""
    first = datetime.date(year, month, 1)
    last = datetime.date(year + (month == 12), month % 12 + 1, 1) - datetime.timedelta(days=1)
    evs = [e for e in events if any(sc.covers_day(e, first + datetime.timedelta(days=i), today) for i in range(last.day))]
    n = sum(len(v) for v in sc.rule_dates_in_range([r for r in rules if r["schedule"]], first, last).values())
    return sorted(evs, key=lambda e: (e["_start"], e["id"])), n


def month_seo(year: int, month: int, events: list, rules: list, today: datetime.date) -> tuple[str, str]:
    title = f"{month_label(year, month)}のセール・お得な日カレンダー"
    evs, _ = month_summary(events, rules, year, month, today)
    active_rules = [r for r in rules if r["schedule"]]
    names = "・".join(dict.fromkeys(f"{pf(r['platform'])['short']}の{r['title']}" for r in active_rules[:4]))
    desc = f"{month_label(year, month)}のAmazon・楽天市場・Yahoo!ショッピング・ヨドバシのセール期間と、{names}などのお得な日を月間カレンダーで一覧。"
    if evs:
        desc += f"この月の大型セールは{len(evs)}件記録しています。"
    else:
        desc += "この月に記録している大型セールはまだありません。"
    return title, desc


def render_month_page(year: int, month: int, events: list, rules: list, today: datetime.date,
                      valid_months: list, is_current: bool) -> str:
    title, desc = month_seo(year, month, events, rules, today)
    url = site_url() + month_path(year, month)
    crumbs = [("トップ", site_url()), ("月間カレンダー", site_url() + "calendar/"), (month_label(year, month), url)]
    evs, _ = month_summary(events, rules, year, month, today)
    listing = ""
    if evs:
        listing = ("<h2>この月の大型セール・特集</h2>\n<ul class='yearlist'>" + "".join(_year_li(e, today) for e in evs) + "</ul>")
    body = (f'<h1 class="pt">{esc(title)}</h1>\n{breadcrumb_nav(crumbs)}\n{render_month_nav(year, month, valid_months)}\n'
            f'{render_calendar(year, month, events, rules, today)}\n{listing}')
    # 今月のページはトップと同じ内容なので、検索にはトップを正とする
    canonical = site_url() if is_current else url
    return page_shell(title, desc, body, canonical, extra_head=breadcrumb_ld(crumbs), header_ad=True)


def render_calendar_index(valid_months: list, events: list, rules: list, today: datetime.date) -> str:
    rows = []
    for y, m in valid_months:
        evs, n_days = month_summary(events, rules, y, m, today)
        rows.append(f'<a href="/{month_path(y, m)}">{esc(month_label(y, m))}のカレンダー'
                    f'<span class="n">大型セール{len(evs)}件・お得な日{n_days}日</span></a>')
    crumbs = top_crumbs("月間カレンダー", "calendar/")
    body = (f'<h1 class="pt">月間カレンダー</h1>{breadcrumb_nav(crumbs)}\n<div class="monthlist">\n' + "\n".join(rows) + "</div>")
    return page_shell("月間カレンダー", "Amazon・楽天市場・Yahoo!ショッピング・ヨドバシの大型セールとお得な日を月ごとに見られる月間カレンダーの一覧。",
                      body, site_url() + "calendar/", extra_head=breadcrumb_ld(crumbs), header_ad=True)


# ---------------------------------------------------------------------------
# 各ページ
# ---------------------------------------------------------------------------

def render_upcoming_days(rules: list, today: datetime.date) -> str:
    """今日から数日間のお得な日(定例)。"""
    n = int(CONFIG.get("upcoming_days_ahead", 7))
    end = today + datetime.timedelta(days=n)
    by_date = sc.rule_dates_in_range([r for r in rules if r["schedule"]], today, end)
    if not by_date:
        return f"<h2>今日から{n}日間のお得な日</h2>\n<p class='empty'>この期間に記録しているお得な日はありません。</p>"
    lis = []
    for d in sorted(by_date):
        tag = "今日" if d == today else ("明日" if (d - today).days == 1 else "")
        for r in by_date[d]:
            lis.append(f'<li><span class="pb" data-platform="{esc(r["platform"])}">{esc(pf(r["platform"])["short"])}</span>'
                       f'<a href="/daily/#{esc(r["id"])}">{esc(r["title"])}</a>'
                       f'<span class="m">{esc(sc.jp_date(d))}{"・" + tag if tag else ""}{"・" + esc(r["benefit"]) if r["benefit"] else ""}</span></li>')
    return f"<h2>今日から{n}日間のお得な日</h2>\n<ul class='yearlist'>" + "".join(lis) + "</ul>"


def nav_links(events: list, now: datetime.datetime) -> str:
    plinks = "\n".join(f'<a href="/platforms/{esc(p["slug"])}/">{esc(p["name"])}</a>' for p in platforms())
    cuts = '<a href="/calendar/">月間カレンダー</a>\n<a href="/daily/">毎月のお得な日</a>\n<a href="/year/">年間の見通し</a>'
    return f'<div class="chainlist">\n{plinks}\n</div>\n<div class="chainlist">\n{cuts}\n</div>'


def render_top(events: list, rules: list, now: datetime.datetime, valid_months: list) -> str:
    today = now.date()
    y, m = today.year, today.month
    active = sc.sort_active([e for e in events if sc.status_of(e, now) == "active"])
    upcoming = sc.sort_upcoming([e for e in events if sc.status_of(e, now) == "upcoming"])
    parts = [nav_links(events, now),
             f"<h2>{esc(month_label(y, m))}のセール・お得な日カレンダー</h2>",
             render_month_nav(y, m, valid_months),
             render_calendar(y, m, events, rules, today),
             render_upcoming_days(rules, today),
             section("開催中のセール（終了が近い順）", active, now, today, empty="開催中の大型セールはまだ記録がありません。"),
             section("近日開始のセール", upcoming, now, today, empty="近日開始として記録している大型セールはありません。"),
             "<h2>セールを検索</h2>", render_search_box(), SEARCH_JS, render_about()]
    site_name_ld = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": CONFIG["site_title"],
                               "alternateName": ["Sale Calendar Pochi"], "url": site_url()}, ensure_ascii=False)
    return page_shell(CONFIG["site_title"], CONFIG["site_description"], "\n".join(p for p in parts if p),
                      site_url(), extra_head=f'<script type="application/ld+json">{site_name_ld}</script>',
                      header_ad=True, header_note=updated_label(now), is_top=True)


def platform_seo(p: dict, active: list, upcoming: list) -> tuple[str, str]:
    name = p["name"]
    title = f"{name}のセール日程・お得な日一覧"
    bits = [f"{name}の大型セールの開催期間と、毎月のお得な日を記録しています。"]
    soonest = next((e for e in active if e["end_at"]), None)
    if soonest:
        bits.append(f"開催中の「{soonest['title']}」は{until_text(soonest)}。")
    elif upcoming:
        bits.append(f"次は「{upcoming[0]['title']}」が{sc.jp_datetime(upcoming[0]['_start'])}から。")
    else:
        bits.append("現在、開催中・近日開始として記録している大型セールはありません。")
    return title, "".join(bits)


def render_platform_page(p: dict, events: list, rules: list, now: datetime.datetime) -> str:
    today = now.date()
    mine = [e for e in events if e["platform"] == p["slug"]]
    active = sc.sort_active([e for e in mine if sc.status_of(e, now) == "active"])
    upcoming = sc.sort_upcoming([e for e in mine if sc.status_of(e, now) == "upcoming"])
    ended = sorted([e for e in mine if sc.status_of(e, now) == "ended"], key=lambda e: e["_end_x"], reverse=True)
    title, desc = platform_seo(p, active, upcoming)
    url = f"{site_url()}platforms/{p['slug']}/"
    crumbs = [("トップ", site_url()), ("プラットフォーム別", site_url() + "platforms/"), (p["name"], url)]
    link = (f"<p class='linkrow'>{esc(p['name'])}公式サイト：{link_html(p['name'] + 'の公式サイト', p.get('official_url'))}</p>"
            if p.get("official_url") else "")
    my_rules = [r for r in rules if r["platform"] == p["slug"] and r["schedule"]]
    daily = ""
    if my_rules:
        daily = ("<h2>毎月のお得な日</h2>\n<ul class='yearlist'>" + "".join(
            f'<li><a href="/daily/#{esc(r["id"])}">{esc(r["title"])}</a><span class="m">{esc(sc.schedule_text(r))}'
            f'{"・" + esc(r["benefit"]) if r["benefit"] else ""}</span></li>' for r in my_rules) + "</ul>")
    secs = [link,
            section(f"{p['name']}の開催中のセール", active, now, today, empty="現在、開催中として記録している大型セールはありません。"),
            section("近日開始", upcoming, now, today), daily, section("終了したセール", ended, now, today)]
    return list_page(title, title, desc, url, crumbs, "\n".join(s for s in secs if s))


def render_platforms_top(events: list, now: datetime.datetime) -> str:
    rows = []
    for p in platforms():
        n = len([e for e in events if e["platform"] == p["slug"] and sc.status_of(e, now) == "active"])
        rows.append(f'<a href="/platforms/{esc(p["slug"])}/">{esc(p["name"])}のセール日程<span class="n">開催中{n}件</span></a>')
    crumbs = top_crumbs("プラットフォーム別", "platforms/")
    body = f'<h1 class="pt">プラットフォーム別のセール日程</h1>{breadcrumb_nav(crumbs)}<div class="monthlist">\n' + "\n".join(rows) + "</div>"
    return page_shell("プラットフォーム別のセール日程", f"{platform_list_text()}の大型セールとお得な日を、プラットフォーム別に記録しています。",
                      body, site_url() + "platforms/", extra_head=breadcrumb_ld(crumbs), header_ad=True)


def render_daily(rules: list, today: datetime.date) -> str:
    """毎月のお得な日(定例)。ルールから次回の日付を出す。"""
    active = [r for r in rules if r["schedule"]]
    rows = []
    for r in active:
        nxt = sc.next_dates(r, today, 2)
        nxt_txt = "<br>".join(esc(sc.jp_date(d)) for d in nxt) or "—"
        asof = f"（{r['benefit_as_of'][:4]}年{int(r['benefit_as_of'][5:])}月時点）" if r["benefit_as_of"] else ""
        off = link_html("公式ページ", r["official_url"]) if r["official_url"] else "公式ページはプラットフォームのトップから"
        rows.append(
            f'<tr id="{esc(r["id"])}"><td><span class="chain-badge" data-platform="{esc(r["platform"])}">{esc(pf(r["platform"])["short"])}</span><br>'
            f'<b>{esc(r["title"])}</b></td><td>{esc(sc.schedule_text(r))}'
            f'{"<br>" + esc(r["hours"]) if r["hours"] else ""}</td>'
            f'<td>{esc(r["benefit"]) if r["benefit"] else "公式ページでご確認ください"}{esc(asof) if r["benefit"] else ""}</td>'
            f'<td>{esc(entry_text(r["entry_required"]))}</td><td>{nxt_txt}</td><td>{off}</td></tr>')
    crumbs = top_crumbs("毎月のお得な日", "daily/")
    table = (f'<div style="overflow-x:auto"><table class="dailytable"><thead><tr><th>名前</th><th>開催日</th><th>還元の骨格</th>'
             f'<th>エントリー</th><th>次回</th><th>公式</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
             if rows else "<p class='empty'>記録している定例のお得な日はありません。</p>")
    names = "・".join(dict.fromkeys(f"{pf(r['platform'])['short']}の{r['title']}" for r in active[:5]))
    desc = f"{names}など、毎月決まった日に開催されるお得な日の一覧。開催日・還元の骨格・エントリー要否をまとめ、次回の日付も表示します。"
    body = (f'<h1 class="pt">毎月のお得な日</h1>{breadcrumb_nav(crumbs)}\n'
            "<p class='empty'>毎月決まった日に開催されるポイントアップの日です。日付はルールから毎月自動で展開しています。"
            "還元率・上限・エントリーの要否は変更されることがあるので、必ず公式ページでご確認ください。</p>\n"
            f"{table}\n{render_ad_slot()}")
    return page_shell("毎月のお得な日", desc, body, site_url() + "daily/", extra_head=breadcrumb_ld(crumbs), header_ad=True)


def _year_li(ev: dict, today: datetime.date) -> str:
    return (f'<li><span class="pb" data-platform="{esc(ev["platform"])}">{esc(pf(ev["platform"])["short"])}</span>'
            f'<a href="/{esc(event_url(ev))}">{esc(ev["title"])}</a>'
            f'<span class="m">{esc(period_short(ev, today))}</span></li>')


def render_year(events: list, now: datetime.datetime) -> str:
    """年間の見通し。登録済みの大型イベント(定例ルールは含めない)を月ごとに並べる。"""
    today = now.date()
    big = sorted([e for e in events if e["kind"] in ("large", "seasonal")], key=lambda e: (e["_start"], e["id"]))
    parts = []
    for y in sorted({e["_start"].year for e in big}):
        parts.append(f"<h2>{y}年</h2>")
        for m in range(1, 13):
            ms = [e for e in big if e["_start"].year == y and e["_start"].month == m]
            if ms:
                parts.append(f"<h3 style='font-size:14px;margin:12px 0 4px'>{m}月</h3>\n<ul class='yearlist'>"
                             + "".join(_year_li(e, today) for e in ms) + "</ul>")
    if not parts:
        parts.append("<p class='empty'>登録済みの大型セール・季節特集はまだありません。公式発表を確認したものから順に載せていきます。</p>")
    crumbs = top_crumbs("年間の見通し", "year/")
    lead = ("公式の発表を確認して登録した大型セール・季節特集を、開始月ごとに並べています。"
            "未発表の回は載っていません。毎月のお得な日は<a href=\"/daily/\">こちら</a>。")
    body = f'<h1 class="pt">大型セールの年間の見通し</h1>{breadcrumb_nav(crumbs)}\n<p class="empty">{lead}</p>\n' + "\n".join(parts)
    return page_shell("大型セールの年間の見通し", "Amazon・楽天市場・Yahoo!ショッピング・ヨドバシの大型セール・季節特集を、公式発表を確認できたものから月ごとに並べた年間の見通し。",
                      body, site_url() + "year/", extra_head=breadcrumb_ld(crumbs), header_ad=True)


def event_seo_title(ev: dict) -> str:
    name = pf_name(ev["platform"])
    base = f"{ev['title']}はいつまで？"
    return base if name in ev["title"] or pf(ev["platform"])["short"] in ev["title"] else f"{base}（{name}）"


def event_seo_description(ev: dict, now: datetime.datetime) -> str:
    st = sc.status_of(ev, now)
    name = pf_name(ev["platform"])
    bits = [f"{name}の{sc.KINDS[ev['kind']]}「{ev['title']}」の開催期間。", f"{sc.jp_datetime(ev['_start'])}から"]
    if ev["end_at"]:
        bits.append(f"{until_text(ev)}" + ("（終了しました）。" if st == "ended" else "。"))
    else:
        bits.append("、終了日時は公式発表が見当たりません。")
    if ev["benefit"]:
        bits.append(f"還元条件：{ev['benefit']}。")
    return "".join(bits)


def render_facts(ev: dict, now: datetime.datetime) -> str:
    today = now.date()
    st = sc.status_of(ev, now)
    def row(k, v):
        return f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>"
    cnt = count_label(ev, st, today)
    # 状態と日数は閲覧時にJSが書き換える(日数の行は空でも出し、hidden にしておく)
    state_row = f"<tr><th>状態</th><td data-sale-state>{esc(sc.STATE_LABEL[st])}</td></tr>"
    count_row = (f'<tr data-sale-count-wrap{"" if cnt else " hidden"}>'
                 f'<th data-sale-count-label>{esc("あと何日" if st == "active" else "開始まで")}</th>'
                 f'<td data-sale-count>{esc(cnt)}</td></tr>')
    trs = (row("プラットフォーム", pf_name(ev["platform"])) + row("種別", sc.KINDS[ev["kind"]]) + state_row
           + row("期間", period_full(ev)) + row("いつまで", until_text(ev)) + count_row)
    if ev["benefit"]:
        trs += row("還元条件の骨格", ev["benefit"])
    trs += row("エントリー", entry_text(ev["entry_required"]))
    trs += f"<tr><th>公式ページ</th><td>{link_html('公式ページで詳細・条件を見る', ev['official_url'])}</td></tr>"
    if ev["source_url"] != ev["official_url"]:
        trs += f"<tr><th>確認した出典</th><td>{link_html('出典（公式発表）', ev['source_url'])}</td></tr>"
    trs += f"<tr><th>記録を始めた日</th><td>{esc(sc.jp_date(datetime.date.fromisoformat(ev['first_seen']), False))}</td></tr>"
    if ev["last_seen"] != ev["first_seen"]:
        trs += f"<tr><th>最後に確認した日</th><td>{esc(sc.jp_date(datetime.date.fromisoformat(ev['last_seen']), False))}</td></tr>"
    return f"<table class='facts'>{trs}</table>"


def render_event_page(ev: dict, now: datetime.datetime) -> str:
    p = pf(ev["platform"])
    st = sc.status_of(ev, now)
    tags = f"<div class='tags'><span>{esc(sc.KINDS[ev['kind']])}</span><span data-sale-state>{esc(sc.STATE_LABEL[st])}</span></div>"
    purl = f"{site_url()}platforms/{ev['platform']}/"
    canonical = site_url() + event_url(ev)
    body = f"""<nav class="crumbs"><a href="/">トップ</a> &gt; <a href="/platforms/{esc(ev['platform'])}/">{esc(p['name'])}</a></nav>
<div class="detail"{live_attrs(ev)}>
<div class="chain-badge" data-platform="{esc(ev['platform'])}">{esc(p['name'])}</div>
<h1>{esc(ev['title'])}</h1>
{tags}
{render_facts(ev, now)}
<p class="note">還元の条件・対象商品・エントリー方法などの詳細は、公式ページでご確認ください。</p>
{render_ad_slot()}
<p class="linkrow"><a href="/calendar/">月間カレンダーを見る</a> ／ <a href="/platforms/{esc(ev['platform'])}/">{esc(p['name'])}のセール日程を見る</a></p>
</div>"""
    ld = breadcrumb_ld([("トップ", site_url()), (p["name"], purl), (ev["title"], canonical)])
    return page_shell(event_seo_title(ev), event_seo_description(ev, now), body, canonical, extra_head=ld, header_ad=True)


# ---------------------------------------------------------------------------
# robots・sitemap・feed
# ---------------------------------------------------------------------------

# AIの学習データ集め専用のクローラーは断る。検索やAI検索の表示に使うクローラーは集客の入口なので止めない。
AI_TRAINING_BOTS = [
    "GPTBot", "CCBot", "Google-Extended", "Applebot-Extended", "anthropic-ai",
    "ClaudeBot", "Bytespider", "meta-externalagent", "cohere-training-data-crawler",
    "Diffbot", "Omgilibot",
]


def generate_robots() -> str:
    lines = [f"User-agent: {bot}" for bot in AI_TRAINING_BOTS]
    lines += ["Disallow: /", "", "User-agent: *", "Allow: /", "",
              f"Sitemap: {site_url()}sitemap.xml", ""]
    return "\n".join(lines)


def event_lastmod(ev: dict) -> str | None:
    """個別ページの lastmod。人が確認した日(last_seen)。"""
    return ev.get("last_seen") or ev.get("first_seen")


def generate_sitemap(events: list, valid_months: list, current: tuple) -> str:
    base = site_url()
    lastmod = max([d for d in (event_lastmod(e) for e in events) if d], default=None)
    urls = [(base, lastmod), (base + "calendar/", None), (base + "daily/", None), (base + "year/", lastmod),
            (base + "platforms/", None)]
    urls += [(f"{base}platforms/{p['slug']}/", max([event_lastmod(e) for e in events if e["platform"] == p["slug"]], default=None))
             for p in platforms()]
    # 今月のカレンダーはトップと同じ内容(canonicalもトップ)なので載せない
    urls += [(base + month_path(y, m), None) for (y, m) in valid_months if (y, m) != current]
    urls += [(base + event_url(e), event_lastmod(e)) for e in events]
    body = "\n".join(f"<url><loc>{esc(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>" for u, d in urls)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{body}
</urlset>
"""


def generate_feed(events: list, now: datetime.datetime) -> dict:
    """ポチフル連携用の feed.json(ポチフルの feed 仕様 v1)。新しく記録した(first_seen が直近 feed_days 日以内の)
    開催中・近日開始のイベントを、新しい順に最大 feed_max_items 件。画像は無し(brand にプラットフォーム名)。"""
    today = now.date()
    days = int(CONFIG.get("feed_days", 3))
    out = []
    for ev in events:
        if sc.status_of(ev, now) == "ended":
            continue
        fs = datetime.date.fromisoformat(ev["first_seen"])
        if not 0 <= (today - fs).days <= days:
            continue
        note_bits = []
        if ev["end_at"]:
            e = sc.parse_jst(ev["end_at"])[0]
            note_bits.append(f"{e.month}/{e.day}まで")
        else:
            s = ev["_start"]
            note_bits.append(f"{s.month}/{s.day}から")
        if ev["benefit"]:
            note_bits.append(ev["benefit"])
        out.append((ev["first_seen"], ev["platform"], {
            "id": f"sale:{ev['id']}",
            "title": ev["title"],
            "url": site_url() + event_url(ev),
            "date": ev["first_seen"],
            "note": " ".join(note_bits),
            "brand": pf_name(ev["platform"]),
            "source": "sale",
            "source_name": CONFIG["site_title"],
            "icon": None,
        }))
    out.sort(key=lambda t: (t[0], t[1], t[2]["id"]), reverse=True)
    return {
        "version": 1, "site": "sale", "site_name": CONFIG["site_title"], "site_url": site_url(),
        "generated": now.isoformat(timespec="seconds"),
        "items": [t[2] for t in out[:int(CONFIG.get("feed_max_items", 20))]],
    }


# ---------------------------------------------------------------------------
# 書き出し
# ---------------------------------------------------------------------------

def write(path: Path, text: str) -> None:
    atomic_write_text(path, text)


def _prune(parent: Path, keep: set, pattern: str = "*") -> int:
    """parent 直下のディレクトリのうち keep に無いものを消す(生成物の掃除)。"""
    n = 0
    if parent.is_dir():
        for d in parent.glob(pattern):
            if d.is_dir() and d.name not in keep:
                shutil.rmtree(d)
                n += 1
    return n


def generate(data_dir: Path, docs_dir: Path, now: datetime.datetime) -> dict:
    global DOCS
    DOCS = Path(docs_dir)
    today = now.date()
    events, w1 = sc.load_events(Path(data_dir) / "events")
    rules, w2 = sc.load_recurring(Path(data_dir) / "recurring.json")
    warnings = w1 + w2
    DOCS.mkdir(parents=True, exist_ok=True)

    months = sc.month_range(today, int(CONFIG.get("calendar_months_back", 2)), int(CONFIG.get("calendar_months_forward", 6)))
    current = (today.year, today.month)

    write(DOCS / "index.html", render_top(events, rules, now, months))
    write(DOCS / "calendar" / "index.html", render_calendar_index(months, events, rules, today))
    for (y, m) in months:
        write(DOCS / month_path(y, m) / "index.html", render_month_page(y, m, events, rules, today, months, (y, m) == current))
    write(DOCS / "platforms" / "index.html", render_platforms_top(events, now))
    for p in platforms():
        write(DOCS / "platforms" / p["slug"] / "index.html", render_platform_page(p, events, rules, now))
    write(DOCS / "daily" / "index.html", render_daily(rules, today))
    write(DOCS / "year" / "index.html", render_year(events, now))
    for ev in events:
        write(DOCS / event_url(ev) / "index.html", render_event_page(ev, now))

    stale = _prune(DOCS / "events", {e["id"] for e in events})
    stale += _prune(DOCS / "calendar", {f"{y:04d}-{m:02d}" for y, m in months}, "[0-9][0-9][0-9][0-9]-[0-9][0-9]")

    write(DOCS / "search-index.json", json.dumps(build_search_index(events, rules, now, today), ensure_ascii=False))
    write(DOCS / "sitemap.xml", generate_sitemap(events, months, current))
    write(DOCS / "robots.txt", generate_robots())
    write(DOCS / "feed.json", json.dumps(generate_feed(events, now), ensure_ascii=False, indent=1) + "\n")
    write(DOCS / "CNAME", site_url().replace("https://", "").strip("/") + "\n")
    write(DOCS / ".nojekyll", "")
    return {"events": len(events), "rules": len([r for r in rules if r["schedule"]]), "months": len(months),
            "stale_removed": stale, "warnings": warnings}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="セールカレンダーポチの静的サイト生成")
    ap.add_argument("--data-dir", default=str(DATA))
    ap.add_argument("--docs-dir", default=str(ROOT / "docs"))
    ap.add_argument("--now", help="現在日時(JSTのISO 8601。テスト・ローカル確認用。例 2026-12-10T21:00+09:00)")
    ap.add_argument("--today", help="今日の日付(YYYY-MM-DD)。その日の正午(JST)として扱う")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.now:
        now = sc.parse_jst(args.now)[0]
    elif args.today:
        now = sc.at_jst(datetime.date.fromisoformat(args.today), 12, 0)
    else:
        now = sc.jst_now()
    r = generate(Path(args.data_dir), Path(args.docs_dir), now)
    for w in r["warnings"]:
        print(f"警告: {w}", file=sys.stderr)
    print(f"generated: {r['events']} event pages, {r['rules']} recurring rules, {r['months']} month pages, "
          "sitemap.xml, search-index.json, feed.json"
          + (f" / removed {r['stale_removed']} stale pages" if r["stale_removed"] else "")
          + (f" / {len(r['warnings'])} warnings" if r["warnings"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
