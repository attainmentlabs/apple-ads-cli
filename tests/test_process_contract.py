from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest


def run_cli(args: list[str], *, home: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if home is not None:
        env["HOME"] = home
    return subprocess.run(
        [sys.executable, "-m", "apple_ads_cli.cli", *args],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


class ProcessContractTests(unittest.TestCase):
    def test_doctor_json_works_without_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            result = run_cli(["--json", "doctor"], home=home)

        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["command"], "apple-ads")
        self.assertFalse(payload["config_exists"])
        self.assertEqual(payload["config_path"], "~/.apple-ads/config.json")

    def test_invalid_args_emit_json(self) -> None:
        result = run_cli(["--json", "campaigns", "list", "--limit", "0"])

        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_args")

    def test_raw_request_rejects_absolute_url_before_auth(self) -> None:
        result = run_cli(["--json", "request", "get", "https://example.com"])

        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_args")

    def test_version_flag(self) -> None:
        result = run_cli(["--version"])

        self.assertEqual(result.returncode, 0)
        self.assertIn("apple-ads 0.1.0", result.stdout)


if __name__ == "__main__":
    unittest.main()
