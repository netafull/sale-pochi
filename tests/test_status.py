"""状態判定(開始前・開催中・終了・日またぎ・end_at null)と「あと何日」。"""
import unittest

import helpers  # noqa: F401
import sale_common as sc
from helpers import d, ev, t


class TestStatus(unittest.TestCase):
    def test_before_during_after(self):
        e = ev()  # 12/4 20:00 〜 12/11 1:59
        self.assertEqual(sc.status_of(e, t("2026-12-04T19:59")), "upcoming")
        self.assertEqual(sc.status_of(e, t("2026-12-04T20:00")), "active")   # 開始ちょうどは開催中
        self.assertEqual(sc.status_of(e, t("2026-12-08T12:00")), "active")

    def test_end_minute_precision_includes_the_minute(self):
        e = ev(end_at="2026-12-11T01:59+09:00")
        self.assertEqual(sc.status_of(e, t("2026-12-11T01:59")), "active")     # 1:59 台はまだ開催中
        self.assertEqual(sc.status_of(e, t("2026-12-11T02:00")), "ended")

    def test_end_zero_seconds_same_as_minute_precision(self):
        e = ev(end_at="2026-12-11T01:59:00+09:00")
        self.assertEqual(sc.status_of(e, t("2026-12-11T01:59:30")), "active")  # T01:59:00 は T01:59 と同じ(1:59台は開催中)
        self.assertEqual(sc.status_of(e, t("2026-12-11T02:00")), "ended")

    def test_end_with_seconds(self):
        e = ev(end_at="2026-12-07T23:59:59+09:00")
        self.assertEqual(sc.status_of(e, t("2026-12-07T23:59:59")), "active")
        self.assertEqual(sc.status_of(e, t("2026-12-08T00:00")), "ended")
        self.assertEqual(sc.end_date_of(e), d("2026-12-07"))

    def test_midnight_crossing_end(self):
        e = ev(start_at="2026-12-04T20:00+09:00", end_at="2026-12-05T01:59+09:00")
        self.assertEqual(sc.status_of(e, t("2026-12-05T00:30")), "active")
        self.assertEqual(sc.end_date_of(e), d("2026-12-05"))
        self.assertEqual(sc.days_left(e, d("2026-12-04")), 1)
        self.assertEqual(sc.left_label(e, d("2026-12-05")), "本日まで")
        self.assertEqual(sc.left_label(e, d("2026-12-06")), "")

    def test_end_2359_does_not_leak_to_next_day(self):
        e = ev(end_at="2026-12-07T23:59+09:00")
        self.assertEqual(sc.end_date_of(e), d("2026-12-07"))
        self.assertEqual(sc.status_of(e, t("2026-12-08T00:00")), "ended")

    def test_end_null_stays_active(self):
        e = ev(end_at=None)
        self.assertEqual(sc.status_of(e, t("2026-12-04T19:00")), "upcoming")
        self.assertEqual(sc.status_of(e, t("2030-01-01T00:00")), "active")
        self.assertIsNone(sc.end_date_of(e))
        self.assertIsNone(sc.days_left(e, d("2026-12-10")))
        self.assertEqual(sc.left_label(e, d("2026-12-10")), "")

    def test_left_label(self):
        e = ev()
        self.assertEqual(sc.left_label(e, d("2026-12-08")), "あと3日")
        self.assertEqual(sc.left_label(e, d("2026-12-11")), "本日まで")

    def test_starts_label(self):
        e = ev()
        self.assertEqual(sc.starts_label(e, d("2026-12-04")), "本日開始")
        self.assertEqual(sc.starts_label(e, d("2026-12-03")), "明日開始")
        self.assertEqual(sc.starts_label(e, d("2026-12-01")), "3日後に開始")

    def test_sort_active_ends_soonest_first_and_open_ended_last(self):
        a = ev(id="rakuten-a", end_at="2026-12-20T23:59+09:00")
        b = ev(id="rakuten-b", end_at="2026-12-12T23:59+09:00")
        c = ev(id="rakuten-c", end_at=None)
        self.assertEqual([x["id"] for x in sc.sort_active([c, a, b])], ["rakuten-b", "rakuten-a", "rakuten-c"])

    def test_parse_jst_rejects_other_formats(self):
        for bad in ("2026-12-04", "2026-12-04T20:00:00Z", "2026-12-04T20:00:00+00:00", "2026-12-04 20:00", "2026-13-04T20:00+09:00",
                    "2026-12-04T25:00+09:00", None, 20261204):
            with self.assertRaises(ValueError, msg=repr(bad)):
                sc.parse_jst(bad)


if __name__ == "__main__":
    unittest.main()
