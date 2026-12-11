"""定例ルールの展開: 月末・31日が無い月・第n曜日・毎週・年またぎ・実データの読み込み。"""
import unittest

import helpers  # noqa: F401
import sale_common as sc
from helpers import ROOT, d


def rule(schedule, **kw):
    r = {"id": "yahoo-test", "platform": "yahoo", "title": "テスト", "schedule": schedule}
    r.update(kw)
    out, errs = sc.validate_rule(r)
    assert out is not None, errs
    return out


class TestExpand(unittest.TestCase):
    def test_monthly_days_basic(self):
        r = rule({"type": "monthly_days", "days": [15, 5, 25]})
        self.assertEqual(sc.expand_rule(r, 2026, 12), [d("2026-12-05"), d("2026-12-15"), d("2026-12-25")])

    def test_day_30_skipped_in_february(self):
        r = rule({"type": "monthly_days", "days": [5, 10, 15, 20, 25, 30]})
        self.assertEqual(len(sc.expand_rule(r, 2027, 2)), 5)          # 2月は30日が無い
        self.assertEqual(len(sc.expand_rule(r, 2028, 2)), 5)          # うるう年でも30日は無い
        self.assertEqual(len(sc.expand_rule(r, 2026, 12)), 6)

    def test_day_31_skipped_in_30_day_month(self):
        r = rule({"type": "monthly_days", "days": [29, 30, 31]})
        self.assertEqual([x.day for x in sc.expand_rule(r, 2026, 4)], [29, 30])
        self.assertEqual([x.day for x in sc.expand_rule(r, 2026, 12)], [29, 30, 31])
        self.assertEqual([x.day for x in sc.expand_rule(r, 2028, 2)], [29])   # うるう年
        self.assertEqual([x.day for x in sc.expand_rule(r, 2027, 2)], [])

    def test_weekly(self):
        r = rule({"type": "weekly", "weekday": "sun"})
        self.assertEqual([x.day for x in sc.expand_rule(r, 2026, 12)], [6, 13, 20, 27])
        self.assertEqual(len(sc.expand_rule(r, 2027, 8)), 5)           # 日曜が5回ある月

    def test_nth_weekday(self):
        r = rule({"type": "nth_weekday", "weekday": "sun", "nth": [1, 3]})
        self.assertEqual([x.day for x in sc.expand_rule(r, 2026, 12)], [6, 20])
        last = rule({"type": "nth_weekday", "weekday": "sun", "nth": [-1]})
        self.assertEqual([x.day for x in sc.expand_rule(last, 2026, 12)], [27])

    def test_fifth_weekday_only_when_exists(self):
        r = rule({"type": "nth_weekday", "weekday": "fri", "nth": [5]})
        self.assertEqual(sc.expand_rule(r, 2026, 12), [])               # 金曜は4回
        self.assertEqual([x.day for x in sc.expand_rule(r, 2027, 1)], [29])

    def test_null_schedule_is_inactive(self):
        r = rule(None)
        self.assertEqual(sc.expand_rule(r, 2026, 12), [])
        self.assertEqual(sc.schedule_text(r), "")

    def test_range_across_year_boundary(self):
        r = rule({"type": "monthly_days", "days": [1, 31]})
        got = sc.rule_dates_in_range([r], d("2026-12-25"), d("2027-02-02"))
        self.assertEqual(sorted(got), [d("2026-12-31"), d("2027-01-01"), d("2027-01-31"), d("2027-02-01")])

    def test_next_dates(self):
        r = rule({"type": "monthly_days", "days": [5, 15, 25]})
        self.assertEqual(sc.next_dates(r, d("2026-12-25"), 2), [d("2026-12-25"), d("2027-01-05")])
        self.assertEqual(sc.next_dates(r, d("2026-12-26"), 2), [d("2027-01-05"), d("2027-01-15")])

    def test_schedule_text(self):
        self.assertEqual(sc.schedule_text(rule({"type": "monthly_days", "days": [22, 11]})), "毎月11日・22日")
        self.assertEqual(sc.schedule_text(rule({"type": "weekly", "weekday": "sun"})), "毎週日曜日")
        self.assertEqual(sc.schedule_text(rule({"type": "nth_weekday", "weekday": "sun", "nth": [1, -1]})), "毎月第1・最終日曜日")


class TestDatesType(unittest.TestCase):
    def test_expand_only_that_month_sorted_and_deduped(self):
        r = rule({"type": "dates", "dates": ["2026-12-20", "2026-12-06", "2026-12-06", "2027-01-03", "2026-11-29"]})
        self.assertEqual(sc.expand_rule(r, 2026, 12), [d("2026-12-06"), d("2026-12-20")])
        self.assertEqual(sc.expand_rule(r, 2027, 1), [d("2027-01-03")])
        self.assertEqual(sc.expand_rule(r, 2026, 10), [])           # 範囲外の月には出ない

    def test_range_and_next_dates(self):
        r = rule({"type": "dates", "dates": ["2026-12-06", "2027-01-03"]})
        self.assertEqual(sorted(sc.rule_dates_in_range([r], d("2026-12-01"), d("2026-12-31"))), [d("2026-12-06")])
        self.assertEqual(sc.next_dates(r, d("2026-12-07"), 2), [d("2027-01-03")])

    def test_empty_list_is_valid_and_expands_to_nothing(self):
        r = rule({"type": "dates", "dates": []})
        self.assertEqual(sc.expand_rule(r, 2026, 12), [])

    def test_invalid_dates_are_rejected(self):
        for bad in (["2026-02-30"], ["2026/12/06"], ["2026-12-6"], [20261206], "2026-12-06", ["2026-12-06", "x"]):
            out, errs = sc.validate_rule({"id": "yahoo-x", "platform": "yahoo", "title": "x",
                                          "schedule": {"type": "dates", "dates": bad}})
            self.assertIsNone(out, bad)
            self.assertTrue(errs)

    def test_schedule_text(self):
        self.assertIn("発表", sc.schedule_text(rule({"type": "dates", "dates": ["2026-12-06"]})))


class TestValidateRule(unittest.TestCase):
    def test_bad_schedules(self):
        for bad in ({"type": "daily"}, {"type": "monthly_days", "days": []}, {"type": "monthly_days", "days": [32]},
                    {"type": "weekly", "weekday": "xyz"}, {"type": "nth_weekday", "weekday": "sun", "nth": [6]}, "毎月5日"):
            out, errs = sc.validate_rule({"id": "yahoo-x", "platform": "yahoo", "title": "x", "schedule": bad})
            self.assertIsNone(out, bad)
            self.assertTrue(errs)

    def test_bad_platform_and_url(self):
        self.assertIsNone(sc.validate_rule({"id": "x", "platform": "mercari", "title": "x"})[0])
        self.assertIsNone(sc.validate_rule({"id": "x", "platform": "yahoo", "title": "x", "official_url": "http://a.test/"})[0])


class TestRealRecurring(unittest.TestCase):
    """data/recurring.json(資料に基づく実データ)の読み込みと展開。"""

    @classmethod
    def setUpClass(cls):
        cls.rules, cls.warnings = sc.load_recurring(ROOT / "data" / "recurring.json")
        cls.by_id = {r["id"]: r for r in cls.rules}

    def test_loads_without_warnings(self):
        self.assertEqual(self.warnings, [])
        self.assertEqual(len(self.rules), 8)

    def test_dates_december_2026(self):
        days = lambda i: [x.day for x in sc.expand_rule(self.by_id[i], 2026, 12)]  # noqa: E731
        self.assertEqual(days("rakuten-5-0"), [5, 10, 15, 20, 25, 30])
        self.assertEqual(days("rakuten-wonderful-day"), [1])
        self.assertEqual(days("rakuten-goaiko-kanshaday"), [18])
        self.assertEqual(days("yahoo-5-day"), [5, 15, 25])
        self.assertEqual(days("yahoo-first-day"), [1])
        self.assertEqual(days("yahoo-kanshaday"), [11, 22])

    def test_ikuji_and_premium_sunday(self):
        days = lambda i: [x.day for x in sc.expand_rule(self.by_id[i], 2026, 12)]  # noqa: E731
        self.assertEqual(days("rakuten-ikuji-no-hi"), [18, 19, 20])
        # プレミアムな日曜日は公式で確認できた日付だけ
        self.assertEqual(days("yahoo-premium-sunday"), [6, 13])
        self.assertEqual(sc.expand_rule(self.by_id["yahoo-premium-sunday"], 2027, 1), [])

    def test_official_fields_are_https_and_dated(self):
        for r in self.rules:
            if r["official_url"]:
                self.assertTrue(r["official_url"].startswith("https://"))
                self.assertTrue(r["verified_at"], r["id"])


if __name__ == "__main__":
    unittest.main()
