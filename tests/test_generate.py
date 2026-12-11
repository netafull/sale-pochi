"""サイト生成: 主要ページ・0件時・feed.json・sitemap・検索・HTMLの閉じ忘れ・掃除。"""
import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

import helpers  # noqa: F401
import generate_site as g
import sale_common as sc
from helpers import TempData, d, t

NOW = t("2026-12-10T21:00")
ALL = ["rakuten-supersale-test", "amazon-bf-test", "yahoo-ppf-test", "yodobashi-open-test",
       "amazon-newyear-test", "rakuten-marathon-test"]


def build(base: Path, now=NOW) -> Path:
    r = g.generate(base / "data", base / "docs", now)
    build.last = r
    return base / "docs"


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


class _Balance(HTMLParser):
    VOID = {"meta", "link", "img", "input", "br", "hr"}

    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append((tag, self.getpos()))
        else:
            self.stack.pop()


class TestWithEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._ctx = TempData(ALL)
        cls.base = cls._ctx.__enter__()
        cls.docs = build(cls.base)

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__()

    def test_all_pages_exist(self):
        for rel in ("index.html", "calendar/index.html", "calendar/2026-12/index.html", "calendar/2027-01/index.html",
                    "platforms/index.html", "platforms/amazon/index.html", "platforms/rakuten/index.html",
                    "platforms/yahoo/index.html", "platforms/yodobashi/index.html", "daily/index.html", "year/index.html",
                    "search-index.json", "sitemap.xml", "robots.txt", "feed.json", "CNAME", ".nojekyll",
                    "events/rakuten-supersale-test/index.html"):
            self.assertTrue((self.docs / rel).is_file(), rel)
        self.assertEqual(len(list((self.docs / "events").glob("*/index.html"))), 6)
        self.assertEqual(read(self.docs / "CNAME").strip(), "sale.netaful.jp")
        self.assertEqual(len(list((self.docs / "calendar").glob("[0-9]*"))), 9)    # 今月 + 前2 + 後6

    def test_top_has_calendar_bars_and_badges(self):
        top = read(self.docs / "index.html")
        self.assertIn("2026年12月のセール・お得な日カレンダー", top)
        self.assertIn('class="cal-grid"', top)
        self.assertIn('class="cal-m"', top)
        self.assertIn("テスト用 楽天スーパーSALE", top)
        self.assertIn('href="/events/rakuten-supersale-test/"', top)
        self.assertIn("楽天 5と0のつく日", top)          # 定例の札
        self.assertIn("Yahoo! 5のつく日", top)
        self.assertIn("開催中のセール（終了が近い順）", top)
        self.assertIn("近日開始のセール", top)
        self.assertIn("あと1日", top)                    # 12/11 まで → 12/10 時点であと1日
        self.assertIn('href="/calendar/2026-11/"', top)  # 前月
        self.assertIn('href="/calendar/2027-01/"', top)  # 翌月

    def test_active_order_ends_soonest_first(self):
        top = read(self.docs / "index.html")
        i = top.index("開催中のセール（終了が近い順）")
        sec = top[i:top.index("近日開始のセール")]
        self.assertLess(sec.index("楽天スーパーSALE"), sec.index("終了日未定の特集"))
        self.assertNotIn("Amazonブラックフライデー", sec)   # 12/7 に終了済み
        self.assertNotIn("超PayPay祭", sec)                 # まだ開始前

    def test_event_page_facts(self):
        p = read(self.docs / "events/rakuten-supersale-test/index.html")
        self.assertIn("<title>テスト用 楽天スーパーSALEはいつまで？｜セールカレンダーポチ</title>", p)
        self.assertIn("2026年12月4日（金）20:00〜2026年12月11日（金）1:59", p)
        self.assertIn("2026年12月11日（金）1:59まで", p)
        self.assertIn("あと1日", p)
        self.assertIn("<th>エントリー</th><td>必要</td>", p)
        self.assertIn("ショップ買いまわり最大10倍", p)
        self.assertIn('href="https://example.test/event"', p)

    def test_event_page_open_ended_and_unknown_entry(self):
        p = read(self.docs / "events/yodobashi-open-test/index.html")
        self.assertIn("公式発表が見当たりません", p)
        self.assertIn("公式ページでご確認ください", p)

    def test_month_pages(self):
        m = read(self.docs / "calendar/2027-01/index.html")
        self.assertIn("2027年1月のセール・お得な日カレンダー", m)
        self.assertIn("テスト用 Amazon初売り", m)
        self.assertIn("テスト用 お買い物マラソン（月またぎ）", m)    # 12/28 〜 1/2 は両月に出る
        self.assertIn('<link rel="canonical" href="https://sale.netaful.jp/calendar/2027-01/">', m)
        cur = read(self.docs / "calendar/2026-12/index.html")
        self.assertIn('<link rel="canonical" href="https://sale.netaful.jp/">', cur)   # 今月はトップが正

    def test_platform_page(self):
        p = read(self.docs / "platforms/rakuten/index.html")
        self.assertIn("楽天市場のセール日程・お得な日一覧", p)
        self.assertIn("テスト用 楽天スーパーSALE", p)
        self.assertIn("5と0のつく日", p)
        self.assertNotIn("テスト用 Amazon", p)

    def test_daily_page(self):
        p = read(self.docs / "daily/index.html")
        self.assertIn('id="rakuten-5-0"', p)
        self.assertIn("毎月5日・10日・15日・20日・25日・30日", p)
        self.assertIn("2026年12月11日（金）", p)           # ヤフショ感謝デー 次回
        self.assertNotIn("プレミアムな日曜日", p)           # 日程未確認のルールは出さない

    def test_year_page(self):
        p = read(self.docs / "year/index.html")
        self.assertIn("<h2>2026年</h2>", p)
        self.assertIn("<h2>2027年</h2>", p)
        self.assertIn("テスト用 Amazon初売り", p)

    def test_feed_json_shape(self):
        feed = json.loads(read(self.docs / "feed.json"))
        self.assertEqual(feed["version"], 1)
        self.assertEqual(feed["site"], "sale")
        self.assertEqual(feed["site_url"], "https://sale.netaful.jp/")
        self.assertEqual(feed["generated"], "2026-12-10T21:00:00+09:00")
        # first_seen が12/7〜12/10 かつ終了していないもの: 初売り(12/10)・超PayPay祭(12/9)
        self.assertEqual([i["id"] for i in feed["items"]], ["sale:amazon-newyear-test", "sale:yahoo-ppf-test"])
        item = feed["items"][1]
        self.assertEqual(set(item), {"id", "title", "url", "date", "note", "brand", "source", "source_name", "icon"})
        self.assertEqual(item["source"], "sale")
        self.assertEqual(item["brand"], "Yahoo!ショッピング")
        self.assertEqual(item["url"], "https://sale.netaful.jp/events/yahoo-ppf-test/")
        self.assertIsNone(item["icon"])

    def test_sitemap_and_robots(self):
        sm = read(self.docs / "sitemap.xml")
        self.assertIn("<loc>https://sale.netaful.jp/events/amazon-bf-test/</loc>", sm)
        self.assertIn("<loc>https://sale.netaful.jp/calendar/2027-01/</loc>", sm)
        self.assertNotIn("<loc>https://sale.netaful.jp/calendar/2026-12/</loc>", sm)   # 今月はトップと同内容
        self.assertIn("<loc>https://sale.netaful.jp/daily/</loc>", sm)
        self.assertIn("Sitemap: https://sale.netaful.jp/sitemap.xml", read(self.docs / "robots.txt"))

    def test_search_index(self):
        idx = json.loads(read(self.docs / "search-index.json"))
        names = {i["n"] for i in idx}
        self.assertIn("テスト用 楽天スーパーSALE", names)
        self.assertIn("5と0のつく日", names)
        self.assertNotIn("プレミアムな日曜日", names)
        for i in idx:
            self.assertTrue(i["u"].startswith("/"))

    def test_all_html_is_balanced(self):
        files = list(self.docs.rglob("*.html"))
        self.assertGreater(len(files), 20)
        for f in files:
            p = _Balance()
            p.feed(read(f))
            self.assertEqual(p.errors, [], f)
            self.assertEqual(p.stack, [], f)

    def test_ga_and_ads(self):
        top = read(self.docs / "index.html")
        import json as _json
        ga = _json.loads((helpers.ROOT / "config.json").read_text(encoding="utf-8")).get("ga_measurement_id", "")
        if ga:
            self.assertIn(f"googletagmanager.com/gtag/js?id={ga}", top)
        else:
            self.assertNotIn("googletagmanager", top)        # GA4 は空の間はタグを出さない
        self.assertIn("pagead2.googlesyndication.com", top)
        if ga:
            self.assertIn("当サイトはGoogle AdSenseを掲載し、Googleアナリティクスを使っています。いずれもCookieを使うことがあります。", top)
        else:
            self.assertIn("当サイトはGoogle AdSenseを掲載しています。Cookieを使うことがあります。", top)
        self.assertIn("関係のない非公式サイトです", top)
        self.assertIn("ポチフル", top)


class TestMobileCalendar(unittest.TestCase):
    """狭い画面用: 7列のマス目の印・ほか n件・詳細パネル(今日の静的出力と日ごとのデータ)。"""

    @classmethod
    def setUpClass(cls):
        cls._ctx = TempData(ALL)
        cls.base = cls._ctx.__enter__()
        cls.docs = build(cls.base)
        cls.top = read(cls.docs / "index.html")
        cls.mobile = cls.top[cls.top.index('class="cal-m"'):cls.top.index('class="cal-legend"')]

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__()

    def cell(self, iso):
        i = self.mobile.index(f'data-date="{iso}"')
        return self.mobile[i:self.mobile.index("</button>", i)]

    def test_grid_has_one_button_per_day_and_dow_header(self):
        self.assertEqual(self.mobile.count('<button type="button" class="mc'), 31)
        self.assertIn('class="mdow sun"', self.mobile)
        self.assertIn('class="mdow sat"', self.mobile)

    def test_marks_use_platform_letters_and_colors(self):
        c = self.cell("2026-12-01")     # Amazon BF・楽天ワンダフルデー・Yahoo!ファーストデイ = 3件ちょうど
        self.assertIn('<span class="mk" data-platform="amazon">A</span>', c)
        self.assertIn('<span class="mk" data-platform="rakuten">楽</span>', c)
        self.assertIn('<span class="mk" data-platform="yahoo">Y</span>', c)
        self.assertEqual(c.count('class="mk"'), 3)
        self.assertNotIn("ほか", c)

    def test_more_label_when_marks_overflow(self):
        c = self.cell("2026-12-05")     # Amazon BF・楽天SS・楽天5と0・Yahoo!5のつく日 = 4件 → 印3つ+ほか1件
        self.assertEqual(c.count('class="mk"'), 3)
        self.assertIn('<span class="mmore">ほか1件</span>', c)
        self.assertIn('aria-label="12月5日、4件"', c)
        self.assertNotIn("ほか", self.cell("2026-12-10"))       # ヨドバシ+楽天5と0 = 2件

    def test_today_is_highlighted_and_panel_is_static(self):
        c = self.mobile[self.mobile.index('class="mc today"'):]
        self.assertIn('data-date="2026-12-10"', c[:200])
        self.assertIn('aria-pressed="true"', c[:200])
        self.assertIn('<span class="mt">今日</span>', c[:400])
        self.assertIn('<div class="dp" id="dp-2026-12-10">', self.mobile)      # 今日のパネルは hidden なし
        self.assertNotIn('id="dp-2026-12-10" hidden', self.mobile)
        self.assertIn('id="dp-2026-12-11" hidden', self.mobile)               # 他の日は hidden
        self.assertIn("2026年12月10日（木）（今日）", self.mobile)

    def test_panel_content_for_a_day(self):
        i = self.mobile.index('id="dp-2026-12-04"')
        panel = self.mobile[i:self.mobile.index("</div></div>", i)]
        self.assertIn("テスト用 楽天スーパーSALE", panel)
        self.assertIn("期間：12/4(金) 20:00 〜 12/11(金) 1:59", panel)
        self.assertIn("ショップ買いまわり最大10倍", panel)
        self.assertIn('href="/events/rakuten-supersale-test/"', panel)
        i = self.mobile.index('id="dp-2026-12-15"')
        panel = self.mobile[i:self.mobile.index("</div></div>", i)]
        self.assertIn("5と0のつく日", panel)
        self.assertIn("楽天カード利用で合計4倍", panel)
        self.assertIn("5のつく日", panel)
        self.assertIn("0:00〜23:59", panel)
        i = self.mobile.index('id="dp-2026-12-13"')
        self.assertIn("予定はありません", self.mobile[i:i + 300])

    def test_open_ended_event_period(self):
        i = self.mobile.index('id="dp-2026-12-09"')
        self.assertIn("12/8(火) 10:00 〜（終了日時は公式発表なし）", self.mobile[i:i + 900])

    def test_cells_are_keyboard_buttons_with_labels(self):
        self.assertIn('aria-label="12月5日、4件"', self.mobile)
        self.assertIn('aria-label="12月13日、予定なし"', self.mobile)
        self.assertIn("addEventListener('click'", self.top)

    def test_wide_grid_still_present(self):
        self.assertIn('class="cal-grid"', self.top)
        self.assertIn("@media (max-width: 720px)", self.top)

    def test_other_month_initial_day_is_first_day_with_entries(self):
        m = read(self.docs / "calendar/2027-01/index.html")
        m = m[m.index('class="cal-m"'):]
        # 1/1 はワンダフルデー等があるので1日が初期表示
        self.assertIn('<div class="dp" id="dp-2027-01-01">', m)
        self.assertNotIn("今日</span>", m[:m.index('class="cal-legend"')])

    def test_month_with_nothing_starts_on_the_first(self):
        with TempData([], recurring=False) as b3:
            docs = build(b3)
            m = read(docs / "calendar/2027-03/index.html")
            self.assertIn('<div class="dp" id="dp-2027-03-01">', m)
            self.assertIn("予定はありません", m)

    def test_dates_rule_expands_into_mobile_cells(self):
        with TempData([], recurring=False) as b4:
            helpers.write_json(b4 / "data" / "recurring.json", {"rules": [
                {"id": "yahoo-sun", "platform": "yahoo", "title": "プレミアムな日曜日", "benefit": "＋5％",
                 "schedule": {"type": "dates", "dates": ["2026-12-13", "2026-12-13", "2027-01-10"]}}]})
            docs = build(b4)
            top = read(docs / "index.html")
            self.assertIn("Yahoo! プレミアムな日曜日", top)
            m = top[top.index('class="cal-m"'):]
            i = m.index('data-date="2026-12-13"')
            self.assertIn('data-platform="yahoo">Y<', m[i:m.index("</button>", i)])
            self.assertEqual(top.count("Yahoo! プレミアムな日曜日"), 1)   # 重複は1つ
            self.assertEqual(sorted(sc.expand_rule(sc.load_recurring(b4 / "data" / "recurring.json")[0][0], 2027, 1)),
                             [d("2027-01-10")])


class TestZeroEvents(unittest.TestCase):
    def test_top_works_with_recurring_only(self):
        with TempData([]) as base:
            docs = build(base)
            top = read(docs / "index.html")
            self.assertIn("楽天 5と0のつく日", top)
            self.assertIn("開催中の大型セールはまだ記録がありません", top)
            self.assertIn("近日開始として記録している大型セールはありません", top)
            self.assertEqual(json.loads(read(docs / "feed.json"))["items"], [])
            self.assertIn("登録済みの大型セール・季節特集はまだありません", read(docs / "year/index.html"))
            self.assertEqual(list((docs / "events").glob("*")), [])
            self.assertIn("現在、開催中として記録している大型セールはありません", read(docs / "platforms/amazon/index.html"))
            self.assertEqual(build.last["events"], 0)

    def test_no_data_at_all(self):
        with TempData([], recurring=False) as base:
            docs = build(base)
            top = read(docs / "index.html")
            self.assertIn("<h1>", top)
            self.assertIn("この期間に記録しているお得な日はありません", top)
            self.assertIn("記録している定例のお得な日はありません", read(docs / "daily/index.html"))

    def test_missing_events_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = g.generate(Path(tmp) / "nodata", Path(tmp) / "docs", NOW)
            self.assertEqual(r["events"], 0)
            self.assertTrue((Path(tmp) / "docs" / "index.html").is_file())

    def test_broken_event_is_excluded_not_fatal(self):
        with TempData(["amazon-bf-test"]) as base:
            (base / "data" / "events" / "amazon-broken.json").write_text("{", encoding="utf-8")
            docs = build(base)
            self.assertEqual(build.last["events"], 1)
            self.assertEqual(len(build.last["warnings"]), 1)
            self.assertFalse((docs / "events" / "amazon-broken").exists())


class TestStateOverTime(unittest.TestCase):
    def test_same_data_different_day(self):
        with TempData(["rakuten-supersale-test"]) as base:
            docs = build(base, t("2026-12-03T10:00"))
            top = read(docs / "index.html")
            self.assertIn("明日開始", top)
            self.assertIn("開催中の大型セールはまだ記録がありません", top)
            docs = build(base, t("2026-12-11T01:30"))            # 日またぎの終了前
            self.assertIn("本日まで", read(docs / "index.html"))
            docs = build(base, t("2026-12-11T02:00"))
            top = read(docs / "index.html")
            self.assertIn("開催中の大型セールはまだ記録がありません", top)
            self.assertIn("終了", read(docs / "events/rakuten-supersale-test/index.html"))

    def test_stale_pages_are_removed(self):
        with TempData(["amazon-bf-test", "yahoo-ppf-test"]) as base:
            docs = build(base)
            self.assertTrue((docs / "events/yahoo-ppf-test").is_dir())
            (base / "data" / "events" / "yahoo-ppf-test.json").unlink()
            docs = build(base)
            self.assertFalse((docs / "events/yahoo-ppf-test").exists())
            self.assertGreaterEqual(build.last["stale_removed"], 1)
            # 今月が進むと範囲外の月ページも消える
            docs = build(base, t("2027-03-10T10:00"))
            self.assertFalse((docs / "calendar/2026-10").exists())
            self.assertTrue((docs / "calendar/2027-03/index.html").is_file())


class TestConfigSwitches(unittest.TestCase):
    def test_ga_tag_when_set_and_accent_overridable(self):
        saved = dict(g.CONFIG)
        try:
            g.CONFIG["ga_measurement_id"] = "G-TEST123"
            g.CONFIG["site_accent"] = "#123456"
            with TempData([]) as base:
                top = read(build(base) / "index.html")
            self.assertIn("googletagmanager.com/gtag/js?id=G-TEST123", top)
            self.assertIn("--accent: #123456", top)
            self.assertIn("Googleアナリティクスを使っています", top)
        finally:
            g.CONFIG.clear()
            g.CONFIG.update(saved)

    def test_icons_only_when_files_exist(self):
        with TempData([]) as base:
            docs = build(base)
            self.assertNotIn('<link rel="icon"', read(docs / "index.html"))
            (docs / "assets").mkdir()
            (docs / "assets" / "favicon.png").write_bytes(b"x")
            g.DOCS = docs
            self.assertIn('<link rel="icon"', g.page_shell("t", "d", "", "https://sale.netaful.jp/"))


if __name__ == "__main__":
    unittest.main()
