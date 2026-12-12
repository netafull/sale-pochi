"""閲覧時の状態補正: 生成HTMLの data 属性と、境界値表(Python と JS で共有)。ネットワーク不使用。"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401
import generate_site as g
import sale_common as sc
from helpers import FIXTURES, TempData, ev, t
from test_generate import ALL, NOW, build, read

CASES = json.loads((FIXTURES / "state_cases.json").read_text(encoding="utf-8"))["cases"]


def _event(c) -> dict:
    return ev(start_at=c["start_at"], end_at=c["end_at"])


def python_answer(c) -> tuple[str, str]:
    e, now = _event(c), sc.parse_jst(c["now"])[0]
    st = sc.status_of(e, now)
    cnt = g.count_label(e, st, now.date())
    return st, cnt


class TestCaseTable(unittest.TestCase):
    def test_python_matches_table(self):
        for c in CASES:
            self.assertEqual(python_answer(c), (c["state"], c["count"]), c)


@unittest.skipUnless(shutil.which("node"), "node が無いのでJSの境界値テストは省略(Python側の表のテストは実施)")
class TestJsMatchesTable(unittest.TestCase):
    def test_js_calc_matches_table(self):
        inputs = []
        for c in CASES:
            e = _event(c)
            end_x = e["_end_x"]
            inputs.append({"start": int(e["_start"].timestamp() * 1000),
                           "end_x": None if end_x is None else int(end_x.timestamp() * 1000),
                           "now": int(sc.parse_jst(c["now"])[0].timestamp() * 1000),
                           "state": c["state"], "count": c["count"]})
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / "live.js"
            js.write_text(g.LIVE_JS_BODY, encoding="utf-8")
            data = Path(tmp) / "cases.json"
            data.write_text(json.dumps(inputs), encoding="utf-8")
            runner = ("const m=require(process.argv[1]);const cs=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
                      "const bad=cs.filter(c=>{const r=m.calc(c.start,c.end_x,c.now);return r.state!==c.state||r.count!==c.count;});"
                      "if(bad.length){console.error(JSON.stringify(bad));process.exit(1);}")
            r = subprocess.run(["node", "-e", runner, str(js), str(data)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class TestGeneratedAttrs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._ctx = TempData(ALL)
        cls.base = cls._ctx.__enter__()
        cls.docs = build(cls.base)

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__()

    def test_event_page_has_start_and_exclusive_end(self):
        p = read(self.docs / "events/rakuten-supersale-test/index.html")
        # 終了 1:59 は「終了の直後の瞬間」= 2:00 として埋め込まれる(JS側で規則を作り直さない)
        self.assertIn('data-sale-start="2026-12-04T20:00:00+09:00" data-sale-end="2026-12-11T02:00:00+09:00"', p)
        self.assertIn("<script>", p.split("data-sale-start")[1])
        self.assertIn("function calc", p)

    def test_end_2359_is_next_midnight_and_open_end_is_empty(self):
        p = read(self.docs / "events/amazon-newyear-test/index.html")
        self.assertIn('data-sale-start="2027-01-03T09:00:00+09:00" data-sale-end="2027-01-08T00:00:00+09:00"', p)
        p = read(self.docs / "events/yodobashi-open-test/index.html")
        self.assertIn('data-sale-start="2026-12-08T10:00:00+09:00" data-sale-end=""', p)

    def test_cards_carry_attrs_and_hooks(self):
        top = read(self.docs / "index.html")
        cards = re.findall(r'<a [^>]*class="item"[^>]*data-state=[^>]*>', top)
        self.assertTrue(cards)
        for c in cards:
            self.assertIn("data-sale-start=", c)
            self.assertIn("data-sale-end=", c)
        self.assertIn("data-sale-state", top)
        self.assertIn("function calc", top)

    def test_static_display_is_unchanged_without_js(self):
        top = read(self.docs / "index.html")
        self.assertIn('<span class="left" data-sale-count>あと1日</span>', top)
        p = read(self.docs / "events/rakuten-supersale-test/index.html")
        self.assertIn("<th>状態</th><td data-sale-state>開催中</td>", p)
        self.assertIn("<th data-sale-count-label>あと何日</th><td data-sale-count>あと1日</td>", p)
        # 日数が無い(終了済み・終了日未定)行は hidden で枠だけ残る
        p = read(self.docs / "events/yodobashi-open-test/index.html")
        self.assertIn("<tr data-sale-count-wrap hidden>", p)

    def test_no_live_script_on_pages_without_events(self):
        self.assertNotIn("function calc", read(self.docs / "daily/index.html"))

    def test_attr_values_are_escaped_iso_only(self):
        for f in self.docs.glob("**/*.html"):
            for v in re.findall(r'data-sale-(?:start|end)="([^"]*)"', read(f)):
                self.assertRegex(v, r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00)?$")


if __name__ == "__main__":
    unittest.main()
