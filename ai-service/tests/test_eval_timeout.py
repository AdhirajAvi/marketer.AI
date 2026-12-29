import time
import unittest

from evals.run_rag_ab import _call_with_timeout


class TestEvalCallWithTimeout(unittest.TestCase):
    def test_fast_function_returns_result(self) -> None:
        result = _call_with_timeout(lambda: "ok", timeout_seconds=1)
        self.assertEqual(result, "ok")

    def test_slow_function_raises_timeout_error(self) -> None:
        with self.assertRaises(TimeoutError):
            _call_with_timeout(lambda: time.sleep(2), timeout_seconds=1)


if __name__ == "__main__":
    unittest.main()
