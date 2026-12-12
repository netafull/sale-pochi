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


class TestUnhashableTypes(unittest.TestCase):
    """kind などに配列・オブジェクト・数値を書いても、落ちずに警告つきで除外する。"""

    def test_bad_kind_types_are_excluded_not_crash(self):
        for i, bad in enumerate([["large"], {"a": 1}, 5, True, None, [[1]]]):
            out, errs = sc.validate_event({**_raw(), "kind": bad}, "rakuten-test")
            self.assertIsNone(out, bad)
            self.assertTrue(errs, bad)

    def test_other_fields_with_odd_types_do_not_crash(self):
        for k in ("id", "platform", "title", "start_at", "end_at", "official_url", "source_url", "first_seen",
                  "last_seen", "entry_required", "benefit"):
            for bad in (["x"], {"a": 1}, 7):
                out, errs = sc.validate_event({**_raw(), k: bad}, "rakuten-test")
                self.assertIsNone(out, (k, bad))

    def test_load_events_keeps_going_with_bad_kind_files(self):
        with TempData(["amazon-bf-test", "rakuten-supersale-test"]) as base:
            for name, kind in (("rakuten-k1", ["large"]), ("rakuten-k2", {"a": 1}), ("rakuten-k3", 3)):
                write_json(base / "data" / "events" / f"{name}.json", {**_raw(), "id": name, "kind": kind})
            events, warnings = sc.load_events(base / "data" / "events")
            self.assertEqual(sorted(e["id"] for e in events), ["amazon-bf-test", "rakuten-supersale-test"])
            self.assertEqual(len(warnings), 3)
            n_ev, n_rule, w = validate.validate_all(base / "data")
            self.assertEqual((n_ev, len(w)), (2, 3))

    def test_unexpected_exception_in_validator_is_converted_to_warning(self):
        orig = sc.validate_event
        def boom(raw, stem):
            raise RuntimeError("想定外")
        sc.validate_event = boom
        try:
            with TempData(["amazon-bf-test"]) as base:
                events, warnings = sc.load_events(base / "data" / "events")
        finally:
            sc.validate_event = orig
        self.assertEqual(events, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("amazon-bf-test.json", warnings[0])

    def test_rules_with_odd_types_are_excluded_not_crash(self):
        good = {"id": "ok-rule", "platform": "rakuten", "title": "OK", "schedule": {"type": "weekly", "weekday": "sun"}}
        bad = [
            {**good, "id": "r1", "platform": ["rakuten"]},
            {**good, "id": "r2", "schedule": {"type": ["weekly"]}},
            {**good, "id": "r3", "schedule": {"type": "weekly", "weekday": {"a": 1}}},
            {**good, "id": "r4", "schedule": {"type": "nth_weekday", "weekday": "sun", "nth": [[1]]}},
            {**good, "id": "r5", "schedule": {"type": "monthly_days", "days": [{"a": 1}]}},
            {**good, "id": "r6", "entry_required": [True]},
            {**good, "id": ["r7"]},
            {**good, "id": "r8", "official_url": ["https://x"]},
            {**good, "id": "r9", "benefit_as_of": ["2026-12"]},
            {**good, "id": "r10", "schedule": {"type": "dates", "dates": [["2026-12-01"]]}},
        ]
        with TempData([], recurring=False) as base:
            write_json(base / "data" / "recurring.json", {"rules": bad + [good]})
            rules, warnings = sc.load_recurring(base / "data" / "recurring.json")
        self.assertEqual([r["id"] for r in rules], ["ok-rule"])
        self.assertEqual(len(warnings), len(bad))

    def test_unexpected_exception_in_rule_validator_is_converted_to_warning(self):
        orig = sc.validate_rule
        def boom(raw):
            raise RuntimeError("想定外")
        sc.validate_rule = boom
        try:
            with TempData([], recurring=False) as base:
                write_json(base / "data" / "recurring.json", {"rules": [{"id": "a"}, {"id": "b"}]})
                rules, warnings = sc.load_recurring(base / "data" / "recurring.json")
        finally:
            sc.validate_rule = orig
        self.assertEqual(rules, [])
        self.assertEqual(len(warnings), 2)


def _raw():
    return json.loads((FIXTURES / "events" / "rakuten-supersale-test.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
