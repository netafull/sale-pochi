import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import helpers  # noqa: F401
import notify


class TestNotify(unittest.TestCase):
    def test_failure_message(self):
        title, body = notify.failure_message()
        self.assertIn("セールカレンダーポチ", title)
        self.assertIn("失敗", title)
        self.assertIn("実行ログ", body)

    def test_skips_without_topic(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(notify, "send") as send:
            buf = io.StringIO()
            with redirect_stdout(buf), mock.patch("sys.argv", ["notify.py", "--failure"]):
                self.assertEqual(notify.main(), 0)
            send.assert_not_called()

    def test_failure_sends(self):
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "t"}, clear=True), mock.patch.object(notify, "send") as send:
            with redirect_stdout(io.StringIO()), mock.patch("sys.argv", ["notify.py", "--failure"]):
                self.assertEqual(notify.main(), 0)
            send.assert_called_once()
            self.assertEqual(send.call_args[0][0], "t")

    def test_warnings_message_is_short_and_has_no_topic(self):
        w = ["a.json: 除外しました。x", "a.json: 読み込めない", "recurring.json rules[1](r): 除外しました。y"]
        title, body = notify.warnings_message(w)
        self.assertIn("3件", title)
        self.assertIn("a.json", body)
        self.assertIn("recurring.json rules[1](r)", body)
        self.assertEqual(body.count("a.json"), 1)    # 同じファイルは1回だけ
        many = [f"f{i}.json: 除外しました。" for i in range(8)]
        self.assertIn("ほか3件", notify.warnings_message(many)[1])

    def test_warnings_sends_only_when_there_are_warnings(self):
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "secret-topic"}, clear=True), mock.patch.object(notify, "send") as send:
            with mock.patch.object(notify, "collect_warnings", return_value=[]), redirect_stdout(io.StringIO()), \
                    mock.patch("sys.argv", ["notify.py", "--warnings"]):
                self.assertEqual(notify.main(), 0)
            send.assert_not_called()
            buf = io.StringIO()
            with mock.patch.object(notify, "collect_warnings", return_value=["bad.json: 除外しました。z"]), redirect_stdout(buf), \
                    mock.patch("sys.argv", ["notify.py", "--warnings"]):
                self.assertEqual(notify.main(), 0)
            send.assert_called_once()
            self.assertEqual(send.call_args[0][0], "secret-topic")
            self.assertNotIn("secret-topic", buf.getvalue())
            self.assertNotIn("secret-topic", send.call_args[0][1] + send.call_args[0][2])

    def test_warnings_skips_without_topic_and_never_fails(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(notify, "send") as send:
            with redirect_stdout(io.StringIO()), mock.patch("sys.argv", ["notify.py", "--warnings"]):
                self.assertEqual(notify.main(), 0)
            send.assert_not_called()
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "t"}, clear=True), mock.patch.object(notify, "send", side_effect=OSError("x")):
            with mock.patch.object(notify, "collect_warnings", return_value=["b.json: 除外"]), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), mock.patch("sys.argv", ["notify.py", "--warnings"]):
                self.assertEqual(notify.main(), 0)

    def test_collect_warnings_on_real_data_is_empty(self):
        self.assertEqual(notify.collect_warnings(), [])

    def test_no_summary_mode(self):
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "t"}, clear=True):
            with mock.patch("sys.argv", ["notify.py", "--summary"]), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(notify.main(), 1)


if __name__ == "__main__":
    unittest.main()
