"""カレンダーの帯・週の並び・日またぎ・終了日未定。"""
import unittest

import helpers  # noqa: F401
import sale_common as sc
from helpers import d, ev


TODAY = d("2026-12-10")


class TestWeeks(unittest.TestCase):
    def test_month_weeks_start_on_sunday(self):
        weeks = sc.month_weeks(2026, 12)   # 12/1 は火曜
        self.assertEqual(weeks[0][0], d("2026-11-29"))
        self.assertEqual(weeks[0][0].weekday(), 6)
        self.assertEqual(weeks[-1][-1], d("2027-01-02"))
        self.assertTrue(all(len(w) == 7 for w in weeks))

    def test_month_range(self):
        self.assertEqual(sc.month_range(d("2026-12-10"), 2, 6)[0], (2026, 10))
        self.assertEqual(sc.month_range(d("2026-12-10"), 2, 6)[-1], (2027, 6))
        self.assertIn((2026, 12), sc.month_range(d("2026-12-10"), 2, 6))


class TestCovers(unittest.TestCase):
    def test_midnight_crossing_covers_end_day(self):
        e = ev(start_at="2026-12-10T20:00+09:00", end_at="2026-12-11T01:59+09:00")
        self.assertTrue(sc.covers_day(e, d("2026-12-10"), TODAY))
        self.assertTrue(sc.covers_day(e, d("2026-12-11"), TODAY))     # 翌日の1:59までかかる
        self.assertFalse(sc.covers_day(e, d("2026-12-12"), TODAY))
        self.assertFalse(sc.covers_day(e, d("2026-12-09"), TODAY))

    def test_end_2359_does_not_cover_next_day(self):
        e = ev(start_at="2026-12-04T00:00+09:00", end_at="2026-12-07T23:59+09:00")
        self.assertTrue(sc.covers_day(e, d("2026-12-07"), TODAY))
        self.assertFalse(sc.covers_day(e, d("2026-12-08"), TODAY))
        self.assertTrue(sc.covers_day(e, d("2026-12-04"), TODAY))
        self.assertFalse(sc.covers_day(e, d("2026-12-03"), TODAY))

    def test_open_ended_runs_from_start_to_today_only(self):
        e = ev(start_at="2026-12-08T10:00+09:00", end_at=None)
        self.assertFalse(sc.covers_day(e, d("2026-12-07"), TODAY))
        self.assertTrue(sc.covers_day(e, d("2026-12-08"), TODAY))
        self.assertTrue(sc.covers_day(e, d("2026-12-10"), TODAY))
        self.assertFalse(sc.covers_day(e, d("2026-12-11"), TODAY))     # 未来には伸ばさない

    def test_open_ended_future_start_covers_only_start_day(self):
        e = ev(start_at="2026-12-20T10:00+09:00", end_at=None)
        self.assertTrue(sc.covers_day(e, d("2026-12-20"), TODAY))
        self.assertFalse(sc.covers_day(e, d("2026-12-21"), TODAY))


class TestWeekBars(unittest.TestCase):
    WEEK1 = [d("2026-11-29") + __import__("datetime").timedelta(days=i) for i in range(7)]   # 11/29(日)〜12/5(土)
    WEEK2 = [d("2026-12-06") + __import__("datetime").timedelta(days=i) for i in range(7)]   # 12/6(日)〜12/12(土)

    def test_bar_spans_and_continuation(self):
        e = ev()  # 12/4(金) 20:00 〜 12/11(金) 1:59
        bars, lanes = sc.week_bars(self.WEEK1, [e], TODAY)
        self.assertEqual(lanes, 1)
        b = bars[0]
        self.assertEqual((b["col_start"], b["col_end"]), (6, 8))        # 金・土
        self.assertFalse(b["cont_left"])
        self.assertTrue(b["cont_right"])                                # 翌週へ続く
        bars2, _ = sc.week_bars(self.WEEK2, [e], TODAY)
        b2 = bars2[0]
        self.assertEqual((b2["col_start"], b2["col_end"]), (1, 7))      # 日〜金(12/11 1:59 まで)
        self.assertTrue(b2["cont_left"])
        self.assertFalse(b2["cont_right"])

    def test_event_outside_week_has_no_bar(self):
        e = ev(start_at="2026-12-20T00:00+09:00", end_at="2026-12-21T23:59+09:00")
        self.assertEqual(sc.week_bars(self.WEEK1, [e], TODAY), ([], 0))

    def test_overlapping_events_use_separate_lanes(self):
        a = ev(id="amazon-a", platform="amazon", start_at="2026-12-01T00:00+09:00", end_at="2026-12-07T23:59+09:00")
        b = ev()
        bars, lanes = sc.week_bars(self.WEEK1, [b, a], TODAY)
        self.assertEqual(lanes, 2)
        self.assertEqual(sorted(x["lane"] for x in bars), [0, 1])

    def test_non_overlapping_events_share_a_lane(self):
        a = ev(id="amazon-a", platform="amazon", start_at="2026-11-29T00:00+09:00", end_at="2026-12-01T23:59+09:00")
        b = ev(id="amazon-b", platform="amazon", start_at="2026-12-04T00:00+09:00", end_at="2026-12-05T23:59+09:00")
        bars, lanes = sc.week_bars(self.WEEK1, [a, b], TODAY)
        self.assertEqual(lanes, 1)

    def test_events_on(self):
        a, b = ev(), ev(id="rakuten-b", start_at="2026-12-20T00:00+09:00", end_at="2026-12-21T23:59+09:00")
        self.assertEqual([e["id"] for e in sc.events_on([a, b], d("2026-12-08"), TODAY)], ["rakuten-test"])


if __name__ == "__main__":
    unittest.main()
