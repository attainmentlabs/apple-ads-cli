from __future__ import annotations

import contextlib
import io
import json
import tempfile
import types
import unittest
from decimal import Decimal
from pathlib import Path

from apple_ads_cli import cli


class Pager:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows
        self.calls: list[dict[str, int]] = []

    def list(self, *, limit: int = 1000, offset: int = 0) -> dict[str, object]:
        self.calls.append({"limit": limit, "offset": offset})
        data = self.rows[offset : offset + limit]
        return {
            "data": data,
            "pagination": {
                "total_results": len(self.rows),
                "start_index": offset,
                "items_per_page": len(data),
            },
        }


class FakeKeywords:
    def __init__(self) -> None:
        self.pager = Pager(
            [
                {
                    "id": 111,
                    "text": "page one",
                    "match_type": "BROAD",
                    "status": "ACTIVE",
                    "bid_amount": {"amount": "1.00", "currency": "USD"},
                },
                {
                    "id": 222,
                    "text": "page two target",
                    "match_type": "BROAD",
                    "status": "ACTIVE",
                    "bid_amount": {"amount": "2.00", "currency": "USD"},
                },
            ]
        )

    def list(self, *, limit: int = 1000, offset: int = 0) -> dict[str, object]:
        return self.pager.list(limit=limit, offset=offset)


class FakeAdGroups:
    def __init__(self) -> None:
        self.keywords_obj = FakeKeywords()

    def list(self, *, limit: int = 1000, offset: int = 0) -> dict[str, object]:
        return {
            "data": [
                {
                    "id": 20,
                    "name": "Ad Group",
                    "status": "ENABLED",
                    "display_status": "RUNNING",
                    "default_bid_amount": {"amount": "1.00", "currency": "USD"},
                }
            ],
            "pagination": {"total_results": 1, "start_index": offset, "items_per_page": 1},
        }

    def __call__(self, ad_group_id: int) -> types.SimpleNamespace:
        if ad_group_id != 20:
            raise AssertionError(f"Expected 20, got {ad_group_id}")
        return types.SimpleNamespace(keywords=self.keywords_obj)


class FakeCampaigns:
    def __init__(self) -> None:
        self.ad_groups_obj = FakeAdGroups()

    def list(self, *, limit: int = 1000, offset: int = 0) -> dict[str, object]:
        return {
            "data": [
                {
                    "id": 10,
                    "name": "Campaign",
                    "status": "ENABLED",
                    "display_status": "RUNNING",
                    "daily_budget_amount": {"amount": "10.00", "currency": "USD"},
                }
            ],
            "pagination": {"total_results": 1, "start_index": offset, "items_per_page": 1},
        }

    def __call__(self, campaign_id: int) -> types.SimpleNamespace:
        if campaign_id != 10:
            raise AssertionError(f"Expected 10, got {campaign_id}")
        return types.SimpleNamespace(ad_groups=self.ad_groups_obj)


def fake_client() -> types.SimpleNamespace:
    return types.SimpleNamespace(campaigns=FakeCampaigns())


class CliContractTests(unittest.TestCase):
    def test_list_all_pages_fetches_until_complete(self) -> None:
        pager = Pager([{"id": 1}, {"id": 2}, {"id": 3}])

        rows, pagination = cli.list_all_pages(pager.list, page_size=2, max_pages=10, label="fake")

        self.assertEqual(rows, [{"id": 1}, {"id": 2}, {"id": 3}])
        self.assertEqual(pagination["returned"], 3)
        self.assertEqual(pagination["page_count"], 2)
        self.assertFalse(pagination["truncated"])
        self.assertEqual(pager.calls, [{"limit": 2, "offset": 0}, {"limit": 2, "offset": 2}])

    def test_list_all_pages_marks_truncated_when_max_pages_is_low(self) -> None:
        pager = Pager([{"id": 1}, {"id": 2}, {"id": 3}])

        rows, pagination = cli.list_all_pages(pager.list, page_size=2, max_pages=1, label="fake")

        self.assertEqual(rows, [{"id": 1}, {"id": 2}])
        self.assertTrue(pagination["truncated"])
        self.assertEqual(pagination["next_offset"], 2)

        with self.assertRaises(cli.CliError) as ctx:
            cli.raise_if_partial("fake", pagination)
        self.assertEqual(ctx.exception.code, "partial_read")

    def test_read_bid_target_finds_keyword_on_second_page(self) -> None:
        target = cli.read_bid_target(fake_client(), 10, 20, 222)

        self.assertEqual(target["keyword"], "page two target")
        self.assertEqual(target["current_bid"], "2.00")
        self.assertEqual(target["current_currency"], "USD")

    def test_json_invalid_args_returns_json_envelope(self) -> None:
        stdout = io.StringIO()

        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as ctx:
            cli.main(
                [
                    "--json",
                    "keywords",
                    "set-bid",
                    "--campaign",
                    "0",
                    "--ad-group",
                    "20",
                    "--keyword",
                    "222",
                    "--bid",
                    "1.25",
                ]
            )

        self.assertEqual(ctx.exception.code, 2)
        payload = json.loads(stdout.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_args")
        self.assertIn("--campaign", payload["error"]["message"])

    def test_profiles_list_masks_ids_by_default(self) -> None:
        original_config_path = cli.CONFIG_PATH
        with tempfile.TemporaryDirectory() as tmp_dir:
            cli.CONFIG_PATH = Path(tmp_dir) / "config.json"
            try:
                cli.save_config(
                    {
                        "default_profile": "demo",
                        "profiles": {
                            "demo": {
                                "org_id": "1234567890",
                                "adam_id": "9876543210",
                                "env_file": "/" + "Users" + "/example/.config/apple-ads/demo.env",
                            }
                        },
                    }
                )

                masked = cli.command_profiles_list(types.SimpleNamespace(reveal=False))
                revealed = cli.command_profiles_list(types.SimpleNamespace(reveal=True))
            finally:
                cli.CONFIG_PATH = original_config_path

        self.assertEqual(masked["rows"][0]["org_id"], "******7890")
        self.assertEqual(masked["rows"][0]["adam_id"], "******3210")
        self.assertEqual(masked["rows"][0]["env_file"], "~/.config/apple-ads/demo.env")
        self.assertEqual(revealed["rows"][0]["org_id"], "1234567890")
        self.assertEqual(revealed["rows"][0]["adam_id"], "9876543210")

    def test_report_rejects_mixed_latest_complete_and_dates_before_auth(self) -> None:
        args = types.SimpleNamespace(
            latest_complete=True,
            start="2026-01-01",
            end=None,
            campaign=[10],
            lookback_days=7,
            nonzero_only=False,
            profile=None,
            env_file=None,
            org=None,
        )

        with self.assertRaises(cli.CliError) as ctx:
            cli.command_report_keywords(args)

        self.assertEqual(ctx.exception.code, "invalid_args")

    def test_request_get_path_rejects_absolute_urls(self) -> None:
        with self.assertRaises(cli.CliError) as ctx:
            cli.clean_api_path("https://example.com/campaigns")

        self.assertEqual(ctx.exception.code, "invalid_args")

    def test_request_get_query_params_parse_key_values(self) -> None:
        self.assertEqual(cli.clean_api_path("/campaigns"), "campaigns")
        self.assertEqual(cli.parse_query_params(["limit=10", "offset=20"]), {"limit": "10", "offset": "20"})

        with self.assertRaises(cli.CliError) as ctx:
            cli.parse_query_params(["limit"])

        self.assertEqual(ctx.exception.code, "invalid_args")

    def test_set_bid_preview_shape_uses_live_target_currency(self) -> None:
        original_client_from_args = cli.client_from_args
        cli.client_from_args = lambda args: (
            fake_client(),
            {"auth_source": "test", "profile": "demo", "org_id_set": True, "org_id": "******7890"},
        )
        try:
            payload = cli.command_keywords_set_bid(
                types.SimpleNamespace(
                    campaign=10,
                    ad_group=20,
                    keyword=222,
                    bid=Decimal("1.25"),
                    currency=None,
                    force_currency=False,
                    apply=False,
                    profile=None,
                    env_file=None,
                    org=None,
                )
            )
        finally:
            cli.client_from_args = original_client_from_args

        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["would_update"]["keyword"], "page two target")
        self.assertEqual(payload["would_update"]["new_bid"], "1.25")
        self.assertEqual(payload["would_update"]["currency"], "USD")
        self.assertEqual(payload["would_update"]["currency_source"], "target")
        self.assertEqual(payload["apply_with"], "--apply")


if __name__ == "__main__":
    unittest.main()
