"""入力検証: 必須項目・日時形式・platform/kind・https・start<=end・壊れたファイルの除外。"""
import io
import json
import unittest
from contextlib import redirect_stdout

import helpers  # noqa: F401
import sale_common as sc
import validate
from helpers import FIXTURES, TempData, ev, write_json


class TestValidateEvent(unittest.TestCase):
    def test_fixtures_are_valid(self):
        events, warnings = sc.load_events(FIXTURES / "events")
        self.assertEqual(warnings, [])
        self.assertEqual(len(events), 6)

    def test_invalid_fixtures_are_all_excluded_with_warnings(self):
        events, warnings = sc.load_events(FIXTURES / "invalid")
        self.assertEqual(events, [])
        self.assertEqual(len(warnings), 9)
        text = "\n".join(warnings)
        for needle in ("platform", "kind", "start_at", "https://", "start_at より前", "ファイル名", "必須項目 title", "読み込めない"):
            self.assertIn(needle, text)

    def test_good_files_survive_alongside_bad_ones(self):
        with TempData(["amazon-bf-test", "rakuten-supersale-test"]) as base:
            write_json(base / "data" / "events" / "rakuten-broken.json", {"id": "rakuten-broken"})
            (base / "data" / "events" / "rakuten-garbage.json").write_text("{", encoding="utf-8")
            events, warnings = sc.load_events(base / "data" / "events")
            self.assertEqual(sorted(e["id"] for e in events), ["amazon-bf-test", "rakuten-supersale-test"])
            self.assertEqual(len(warnings), 2)

    def test_end_may_be_null_and_last_seen_defaults(self):
        e = ev(end_at=None, last_seen=None)
        self.assertIsNone(e["_end_x"])
        self.assertEqual(e["last_seen"], e["first_seen"])

    def test_start_equal_end_is_ok_and_reverse_is_not(self):
        sc.validate_event({**_raw(), "start_at": "2026-12-04T20:00+09:00", "end_at": "2026-12-04T20:00+09:00"}, "rakuten-test")
        out, errs = sc.validate_event({**_raw(), "start_at": "2026-12-05T00:00+09:00", "end_at": "2026-12-04T23:59+09:00"}, "rakuten-test")
        self.assertIsNone(out)

    def test_id_must_start_with_platform(self):
        out, errs = sc.validate_event({**_raw(), "id": "supersale-1"}, "supersale-1")
        self.assertIsNone(out)
        self.assertIn("rakuten-", " ".join(errs))

    def test_entry_required_type(self):
        out, errs = sc.validate_event({**_raw(), "entry_required": "yes"}, "rakuten-test")
        self.assertIsNone(out)

    def test_non_object(self):
        self.assertIsNone(sc.validate_event([], "x")[0])

    def test_dates_must_be_real(self):
        out, errs = sc.validate_event({**_raw(), "first_seen": "2026-02-30"}, "rakuten-test")
        self.assertIsNone(out)


class TestRecurringLoad(unittest.TestCase):
    def test_bad_rules_are_dropped_with_warning(self):
        with TempData(recurring=False) as base:
            write_json(base / "data" / "recurring.json", {"rules": [
                {"id": "yahoo-a", "platform": "yahoo", "title": "A", "schedule": {"type": "monthly_days", "days": [5]}},
                {"id": "yahoo-a", "platform": "yahoo", "title": "重複", "schedule": None},
                {"id": "x", "platform": "nope", "title": "B"},
            ]})
            rules, warnings = sc.load_recurring(base / "data" / "recurring.json")
            self.assertEqual([r["id"] for r in rules], ["yahoo-a"])
            self.assertEqual(len(warnings), 2)

    def test_missing_or_broken_file(self):
        with TempData(recurring=False) as base:
            self.assertEqual(sc.load_recurring(base / "data" / "recurring.json"), ([], []))
            (base / "data" / "recurring.json").write_text("{", encoding="utf-8")
            rules, warnings = sc.load_recurring(base / "data" / "recurring.json")
            self.assertEqual(rules, [])
            self.assertEqual(len(warnings), 1)


class TestValidateCli(unittest.TestCase):
    def run_cli(self, data_dir, *extra):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = validate.main(["--data-dir", str(data_dir), *extra])
        return code, buf.getvalue()

    def test_clean_data_exits_zero(self):
        with TempData(["amazon-bf-test"]) as base:
            code, out = self.run_cli(base / "data", "--strict")
            self.assertEqual(code, 0)
            self.assertIn("警告 0件", out)

    def test_warnings_do_not_fail_unless_strict(self):
        with TempData(["amazon-bf-test"]) as base:
            (base / "data" / "events" / "amazon-bad.json").write_text("{", encoding="utf-8")
            code, out = self.run_cli(base / "data")
            self.assertEqual(code, 0)
            self.assertIn("警告: amazon-bad.json", out)
            code, _ = self.run_cli(base / "data", "--strict")
            self.assertEqual(code, 1)

    def test_repo_data_is_clean(self):
        code, out = self.run_cli(helpers_root() / "data", "--strict")
        self.assertEqual(code, 0, out)


def helpers_root():
    return helpers.ROOT


def _raw():
    return json.loads((FIXTURES / "events" / "rakuten-supersale-test.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
