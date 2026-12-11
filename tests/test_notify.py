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

    def test_no_summary_mode(self):
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "t"}, clear=True):
            with mock.patch("sys.argv", ["notify.py", "--summary"]), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(notify.main(), 1)


if __name__ == "__main__":
    unittest.main()
