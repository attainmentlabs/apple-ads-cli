#!/usr/bin/env python3
"""Composable Apple Ads CLI by Attainment Labs.

This wrapper uses the installed asa_api_client directly for stable JSON reads and
dry-run-first bid updates. It intentionally keeps strategy out of the binary;
profiles provide account defaults, and companion skills or playbooks provide
business rules.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from . import __version__
from .errors import CliError
from .pagination import add_pagination_aggregate, empty_pagination_aggregate, json_default, list_all_pages, model_dump, raise_if_partial
from .redaction import display_path, mask_identifier, profile_display

CONFIG_PATH = Path.home() / ".apple-ads" / "config.json"
DEFAULT_ASA_PYTHON = Path(os.environ.get("ASA_PYTHON", sys.executable))


class JsonArgumentParser(argparse.ArgumentParser):
    json_errors = False

    def error(self, message: str) -> None:
        if self.json_errors:
            print(
                json.dumps(
                    {"ok": False, "error": {"code": "invalid_args", "message": message}},
                    indent=2,
                    sort_keys=True,
                )
            )
            raise SystemExit(2)
        super().error(message)


def emit(payload: Any, json_mode: bool = False) -> None:
    if json_mode:
        print(json.dumps(payload, indent=2, sort_keys=True, default=json_default))
    else:
        print_human(payload)


def print_human(payload: Any) -> None:
    if isinstance(payload, list):
        for row in payload:
            print_human(row)
        return
    if isinstance(payload, dict):
        if "rows" in payload and isinstance(payload["rows"], list):
            rows = payload["rows"]
            if rows:
                print_table(rows)
            else:
                print("(no rows)")
            extras = {k: v for k, v in payload.items() if k != "rows"}
            if extras:
                print(json.dumps(extras, indent=2, default=json_default))
            return
        print(json.dumps(payload, indent=2, default=json_default))
        return
    print(payload)


def print_table(rows: list[dict[str, Any]]) -> None:
    fields = list(rows[0].keys())
    widths = {field: len(field) for field in fields}
    for row in rows:
        for field in fields:
            widths[field] = max(widths[field], len(str(row.get(field, ""))))
    print("  ".join(field.ljust(widths[field]) for field in fields))
    print("  ".join("-" * widths[field] for field in fields))
    for row in rows:
        print("  ".join(str(row.get(field, "")).ljust(widths[field]) for field in fields))


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {"profiles": {}, "default_profile": None}
    try:
        return json.loads(CONFIG_PATH.read_text())
    except json.JSONDecodeError as exc:
        raise CliError(f"Invalid config JSON at {CONFIG_PATH}: {exc}", "invalid_config")


def save_config(config: dict[str, Any]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")


def profile_from_args(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    profiles = config.get("profiles") or {}
    profile_name = getattr(args, "profile", None) or config.get("default_profile")
    profile: dict[str, Any] = {}

    if profile_name:
        if profile_name not in profiles:
            raise CliError(f"Profile not found: {profile_name}", "profile_not_found")
        profile.update(profiles[profile_name])
        profile["name"] = profile_name

    env_file = getattr(args, "env_file", None)
    if env_file:
        profile["env_file"] = env_file
    if getattr(args, "org", None):
        profile["org_id"] = str(args.org)

    return profile


def read_env_file(path: str | Path) -> dict[str, str]:
    env_path = Path(path).expanduser()
    if not env_path.exists():
        raise CliError(f"Env file not found: {env_path}", "env_file_not_found")
    values: dict[str, str] = {}
    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip("'").strip('"')
        values[key] = value
    return values


def apply_profile_env(profile: dict[str, Any]) -> dict[str, Any]:
    auth_source = "env"
    if profile.get("env_file"):
        values = read_env_file(profile["env_file"])
        os.environ.update(values)
        auth_source = "profile_env_file"
    if profile.get("org_id"):
        os.environ["ASA_ORG_ID"] = str(profile["org_id"])
    org_id = os.environ.get("ASA_ORG_ID")
    return {"auth_source": auth_source, "profile": profile.get("name"), "org_id_set": bool(org_id), "org_id": mask_identifier(org_id)}


def client_from_args(args: argparse.Namespace) -> tuple[Any, dict[str, Any]]:
    profile = profile_from_args(args)
    auth_info = apply_profile_env(profile)
    try:
        from asa_api_client import AppleSearchAdsClient
    except Exception as exc:  # pragma: no cover - depends on host install
        raise CliError(f"asa_api_client is not importable in this Python: {exc}", "missing_asa_api_client")
    return AppleSearchAdsClient.from_env(), auth_info


def money_amount(value: Any) -> Decimal:
    if not value:
        return Decimal("0")
    if isinstance(value, dict):
        return Decimal(str(value.get("amount") or "0"))
    return Decimal(str(getattr(value, "amount", "0") or "0"))


def money_currency(value: Any) -> str | None:
    if not value:
        return None
    if isinstance(value, dict):
        currency = value.get("currency")
    else:
        currency = getattr(value, "currency", None)
    return str(currency) if currency else None


def fmt_money(value: Decimal) -> str:
    return f"{value:.4f}"


def cpi(spend: Decimal, installs: int) -> str | None:
    if not installs:
        return None
    return str((spend / Decimal(installs)).quantize(Decimal("0.01")))


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CliError(f"Invalid date {value}; expected YYYY-MM-DD", "invalid_date") from exc


def parse_positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value}") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def parse_decimal(value: str) -> Decimal:
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"invalid decimal: {value}") from exc
    if not parsed.is_finite():
        raise argparse.ArgumentTypeError("must be a finite decimal")
    return parsed


def parse_positive_money(value: str) -> Decimal:
    parsed = parse_decimal(value)
    if parsed <= Decimal("0"):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return parsed


def ensure_positive_money(value: Decimal, label: str) -> None:
    if not value.is_finite() or value <= Decimal("0"):
        raise CliError(f"{label} must be greater than 0", "invalid_bid")


def clean_api_path(value: str) -> str:
    path = value.strip()
    if not path:
        raise CliError("API path is required", "invalid_args")
    if "://" in path or path.startswith("//"):
        raise CliError("API path must be relative to the Apple Ads API base URL", "invalid_args")
    if "?" in path:
        raise CliError("Pass query values with --param key=value instead of embedding them in the path", "invalid_args")
    path = path.lstrip("/")
    parts = [part for part in path.split("/") if part]
    if not parts or any(part in {".", ".."} for part in parts):
        raise CliError("API path must contain only normal relative path segments", "invalid_args")
    if parts[0] == "api":
        raise CliError("API path should be relative to the configured Apple Ads API version, for example campaigns", "invalid_args")
    return "/".join(parts)


def parse_query_params(pairs: list[str] | None) -> dict[str, str]:
    params: dict[str, str] = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise CliError(f"Invalid --param value {pair}; expected key=value", "invalid_args")
        key, value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise CliError("Query parameter key cannot be empty", "invalid_args")
        params[key] = value
    return params


def command_doctor(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    profile: dict[str, Any] = {}
    profile_error = None
    try:
        profile = profile_from_args(args)
        auth_info = apply_profile_env(profile)
    except CliError as exc:
        auth_info = {"auth_source": "missing", "profile": getattr(args, "profile", None), "org_id": None}
        profile_error = {"code": exc.code, "message": str(exc)}

    required = ["ASA_CLIENT_ID", "ASA_TEAM_ID", "ASA_KEY_ID"]
    has_private = bool(os.environ.get("ASA_PRIVATE_KEY_PATH") or os.environ.get("ASA_PRIVATE_KEY"))
    vars_present = {key: bool(os.environ.get(key)) for key in required}
    vars_present["ASA_PRIVATE_KEY_OR_PATH"] = has_private
    vars_present["ASA_ORG_ID"] = bool(os.environ.get("ASA_ORG_ID"))

    import_ok = False
    import_error = None
    try:
        import asa_api_client  # noqa: F401
        import_ok = True
    except Exception as exc:  # pragma: no cover - depends on host install
        import_error = str(exc)

    live_ok = None
    live_error = None
    if args.live:
        try:
            client, _ = client_from_args(args)
            data = model_dump(client.campaigns.list())
            live_ok = isinstance(data, dict)
        except Exception as exc:
            live_ok = False
            live_error = str(exc)

    return {
        "ok": profile_error is None and import_ok and all(vars_present.values()) and (live_ok is not False),
        "command": "apple-ads",
        "config_path": display_path(CONFIG_PATH),
        "config_exists": CONFIG_PATH.exists(),
        "default_profile": config.get("default_profile"),
        "profile": profile.get("name"),
        "profile_values": profile_display(profile, reveal=args.reveal),
        "auth": auth_info,
        "env": vars_present,
        "tools": {
            "asa_api_client_importable": import_ok,
            "asa_api_client_error": import_error,
            "asa_cli": display_path(shutil.which("asa")),
            "asa_tool_python_exists": DEFAULT_ASA_PYTHON.exists(),
        },
        "live_check": {"requested": args.live, "ok": live_ok, "error": live_error},
        "profile_error": profile_error,
    }


def command_profiles_list(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    rows = []
    for name, profile in (config.get("profiles") or {}).items():
        rows.append(
            {
                "name": name,
                "default": name == config.get("default_profile"),
                **profile_display(profile, reveal=args.reveal),
            }
        )
    return {"ok": True, "rows": rows, "config_path": display_path(CONFIG_PATH)}


def command_profiles_set(args: argparse.Namespace) -> dict[str, Any]:
    profile: dict[str, Any] = {}
    if args.org:
        profile["org_id"] = str(args.org)
    if args.env_file:
        profile["env_file"] = str(Path(args.env_file).expanduser())
    if args.adam_id:
        profile["adam_id"] = str(args.adam_id)
    if not profile:
        raise CliError("Provide at least one of --org, --env-file, or --adam-id", "invalid_args")

    if not args.write:
        return {
            "ok": True,
            "dry_run": True,
            "would_write": {"profile": args.name, "config_path": display_path(CONFIG_PATH), "profile_data": profile_display(profile, reveal=True)},
            "apply_with": "--write",
        }
    config = load_config()
    config.setdefault("profiles", {})[args.name] = profile
    if args.default or not config.get("default_profile"):
        config["default_profile"] = args.name
    save_config(config)
    return {
        "ok": True,
        "dry_run": False,
        "profile": args.name,
        "default": config.get("default_profile") == args.name,
        "config_path": display_path(CONFIG_PATH),
    }


def command_campaigns_list(args: argparse.Namespace) -> dict[str, Any]:
    client, auth = client_from_args(args)
    campaigns, pagination = list_all_pages(client.campaigns.list, page_size=args.limit, max_pages=args.max_pages, label="campaigns")
    raise_if_partial("campaigns", pagination, allow_partial=args.allow_partial)
    rows = []
    for campaign in campaigns:
        budget = campaign.get("daily_budget_amount") or campaign.get("daily_budget") or {}
        rows.append(
            {
                "id": campaign.get("id"),
                "name": campaign.get("name"),
                "status": campaign.get("status"),
                "display_status": campaign.get("display_status"),
                "daily_budget": budget.get("amount") if isinstance(budget, dict) else budget,
                "currency": budget.get("currency") if isinstance(budget, dict) else None,
            }
        )
    return {"ok": True, "auth": auth, "partial": pagination.get("truncated"), "pagination": pagination, "rows": rows}


def command_ad_groups_list(args: argparse.Namespace) -> dict[str, Any]:
    client, auth = client_from_args(args)
    ad_groups, pagination = list_all_pages(
        client.campaigns(args.campaign).ad_groups.list,
        page_size=args.limit,
        max_pages=args.max_pages,
        label=f"ad groups for campaign {args.campaign}",
    )
    raise_if_partial("ad groups", pagination, allow_partial=args.allow_partial)
    rows = []
    for ad_group in ad_groups:
        bid = ad_group.get("default_bid_amount") or {}
        rows.append(
            {
                "id": ad_group.get("id"),
                "name": ad_group.get("name"),
                "status": ad_group.get("status"),
                "display_status": ad_group.get("display_status"),
                "default_bid": bid.get("amount") if isinstance(bid, dict) else bid,
                "currency": bid.get("currency") if isinstance(bid, dict) else None,
            }
        )
    return {"ok": True, "auth": auth, "campaign_id": args.campaign, "partial": pagination.get("truncated"), "pagination": pagination, "rows": rows}


def command_keywords_list(args: argparse.Namespace) -> dict[str, Any]:
    client, auth = client_from_args(args)
    keywords, pagination = list_all_pages(
        client.campaigns(args.campaign).ad_groups(args.ad_group).keywords.list,
        page_size=args.limit,
        max_pages=args.max_pages,
        label=f"keywords for campaign {args.campaign} ad group {args.ad_group}",
    )
    raise_if_partial("keywords", pagination, allow_partial=args.allow_partial)
    rows = []
    for keyword in keywords:
        rows.append(keyword_summary(keyword))
    return {
        "ok": True,
        "auth": auth,
        "campaign_id": args.campaign,
        "ad_group_id": args.ad_group,
        "partial": pagination.get("truncated"),
        "pagination": pagination,
        "rows": rows,
    }


def keyword_summary(keyword: dict[str, Any]) -> dict[str, Any]:
    bid = keyword.get("bid_amount") or keyword.get("bidAmount") or {}
    return {
        "id": keyword.get("id"),
        "text": keyword.get("text"),
        "match_type": keyword.get("match_type") or keyword.get("matchType"),
        "status": keyword.get("status"),
        "bid": bid.get("amount") if isinstance(bid, dict) else bid,
        "currency": bid.get("currency") if isinstance(bid, dict) else None,
    }


def id_matches(actual: Any, expected: int) -> bool:
    return str(actual) == str(expected)


def read_bid_target(client: Any, campaign_id: int, ad_group_id: int, keyword_id: int) -> dict[str, Any]:
    try:
        campaigns, campaign_pagination = list_all_pages(client.campaigns.list, page_size=1000, max_pages=100, label="campaigns")
        raise_if_partial("campaigns", campaign_pagination)
    except Exception as exc:
        if isinstance(exc, CliError):
            raise
        raise CliError(f"Failed to read campaigns before bid update: {exc}", "apple_ads_read_failed") from exc
    campaign = next((row for row in campaigns if id_matches(row.get("id"), campaign_id)), None)
    if campaign is None:
        raise CliError(f"Campaign not found: {campaign_id}", "campaign_not_found", details={"pagination": campaign_pagination})

    try:
        ad_groups, ad_group_pagination = list_all_pages(
            client.campaigns(campaign_id).ad_groups.list,
            page_size=1000,
            max_pages=100,
            label=f"ad groups for campaign {campaign_id}",
        )
        raise_if_partial("ad groups", ad_group_pagination)
    except Exception as exc:
        if isinstance(exc, CliError):
            raise
        raise CliError(f"Failed to read ad groups for campaign {campaign_id}: {exc}", "apple_ads_read_failed") from exc
    ad_group = next((row for row in ad_groups if id_matches(row.get("id"), ad_group_id)), None)
    if ad_group is None:
        raise CliError(f"Ad group {ad_group_id} not found in campaign {campaign_id}", "ad_group_not_found", details={"pagination": ad_group_pagination})

    try:
        keywords, keyword_pagination = list_all_pages(
            client.campaigns(campaign_id).ad_groups(ad_group_id).keywords.list,
            page_size=1000,
            max_pages=100,
            label=f"keywords for campaign {campaign_id} ad group {ad_group_id}",
        )
        raise_if_partial("keywords", keyword_pagination)
    except Exception as exc:
        if isinstance(exc, CliError):
            raise
        raise CliError(f"Failed to read keywords for ad group {ad_group_id}: {exc}", "apple_ads_read_failed") from exc
    keyword = next((row for row in keywords if id_matches(row.get("id"), keyword_id)), None)
    if keyword is None:
        raise CliError(
            f"Keyword {keyword_id} not found in campaign {campaign_id} ad group {ad_group_id}; refusing bid preview/apply",
            "keyword_not_found",
            details={"pagination": keyword_pagination},
        )

    keyword_row = keyword_summary(keyword)
    campaign_budget = campaign.get("daily_budget_amount") or campaign.get("daily_budget") or {}
    ad_group_bid = ad_group.get("default_bid_amount") or {}
    current_currency = keyword_row.get("currency") or money_currency(ad_group_bid) or money_currency(campaign_budget)
    return {
        "campaign_id": campaign_id,
        "campaign": campaign.get("name"),
        "campaign_status": campaign.get("status"),
        "campaign_display": campaign.get("display_status"),
        "campaign_currency": money_currency(campaign_budget),
        "ad_group_id": ad_group_id,
        "ad_group": ad_group.get("name"),
        "ad_group_status": ad_group.get("status"),
        "ad_group_display": ad_group.get("display_status"),
        "ad_group_default_bid": money_amount(ad_group_bid) if ad_group_bid else None,
        "ad_group_default_currency": money_currency(ad_group_bid),
        "keyword_id": keyword_id,
        "keyword": keyword_row.get("text"),
        "match_type": keyword_row.get("match_type"),
        "keyword_status": keyword_row.get("status"),
        "current_bid": keyword_row.get("bid"),
        "current_currency": current_currency,
    }


def money_matches(actual: Any, expected: Decimal) -> bool:
    try:
        return Decimal(str(actual)) == expected
    except (InvalidOperation, TypeError, ValueError):
        return False


def command_keywords_live(args: argparse.Namespace) -> dict[str, Any]:
    client, auth = client_from_args(args)
    serving: list[dict[str, Any]] = []
    active_not_serving: list[dict[str, Any]] = []
    read_errors: list[dict[str, Any]] = []
    pagination = {
        "campaigns": {},
        "ad_groups": empty_pagination_aggregate("ad_groups"),
        "keywords": empty_pagination_aggregate("keywords"),
        "truncated": False,
    }
    try:
        campaigns, campaign_pagination = list_all_pages(client.campaigns.list, page_size=1000, max_pages=args.max_pages, label="campaigns")
        pagination["campaigns"] = campaign_pagination
        if campaign_pagination.get("truncated"):
            pagination["truncated"] = True
            read_errors.append({"stage": "campaigns", "error": "campaigns read truncated", "pagination": campaign_pagination})
    except Exception as exc:
        read_errors.append({"stage": "campaigns", "error": str(exc)})
        campaigns = []
    for campaign in campaigns:
        campaign_id = campaign.get("id")
        try:
            ad_groups, ad_group_pagination = list_all_pages(
                client.campaigns(campaign_id).ad_groups.list,
                page_size=1000,
                max_pages=args.max_pages,
                label=f"ad groups for campaign {campaign_id}",
            )
            add_pagination_aggregate(
                pagination["ad_groups"],
                {"campaign_id": campaign_id, "campaign": campaign.get("name")},
                ad_group_pagination,
            )
            if ad_group_pagination.get("truncated"):
                pagination["truncated"] = True
                read_errors.append(
                    {
                        "campaign_id": campaign_id,
                        "campaign": campaign.get("name"),
                        "stage": "ad_groups",
                        "error": "ad groups read truncated",
                        "pagination": ad_group_pagination,
                    }
                )
        except Exception as exc:
            read_errors.append({"campaign_id": campaign_id, "campaign": campaign.get("name"), "stage": "ad_groups", "error": str(exc)})
            continue
        for ad_group in ad_groups:
            try:
                keywords, keyword_pagination = list_all_pages(
                    client.campaigns(campaign_id).ad_groups(ad_group.get("id")).keywords.list,
                    page_size=args.limit,
                    max_pages=args.max_pages,
                    label=f"keywords for campaign {campaign_id} ad group {ad_group.get('id')}",
                )
                add_pagination_aggregate(
                    pagination["keywords"],
                    {
                        "campaign_id": campaign_id,
                        "campaign": campaign.get("name"),
                        "ad_group_id": ad_group.get("id"),
                        "ad_group": ad_group.get("name"),
                    },
                    keyword_pagination,
                )
                if keyword_pagination.get("truncated"):
                    pagination["truncated"] = True
                    read_errors.append(
                        {
                            "campaign_id": campaign_id,
                            "campaign": campaign.get("name"),
                            "ad_group_id": ad_group.get("id"),
                            "ad_group": ad_group.get("name"),
                            "stage": "keywords",
                            "error": "keywords read truncated",
                            "pagination": keyword_pagination,
                        }
                    )
            except Exception as exc:
                read_errors.append(
                    {
                        "campaign_id": campaign_id,
                        "campaign": campaign.get("name"),
                        "ad_group_id": ad_group.get("id"),
                        "ad_group": ad_group.get("name"),
                        "stage": "keywords",
                        "error": str(exc),
                    }
                )
                continue
            for keyword in keywords:
                if keyword.get("status") != "ACTIVE":
                    continue
                bid = keyword.get("bid_amount") or keyword.get("bidAmount") or {}
                row = {
                    "campaign_id": campaign_id,
                    "campaign": campaign.get("name"),
                    "campaign_status": campaign.get("status"),
                    "campaign_display": campaign.get("display_status"),
                    "ad_group_id": ad_group.get("id"),
                    "ad_group": ad_group.get("name"),
                    "ad_group_status": ad_group.get("status"),
                    "ad_group_display": ad_group.get("display_status"),
                    "keyword_id": keyword.get("id"),
                    "keyword": keyword.get("text"),
                    "match_type": keyword.get("match_type") or keyword.get("matchType"),
                    "bid": bid.get("amount") if isinstance(bid, dict) else bid,
                    "currency": bid.get("currency") if isinstance(bid, dict) else None,
                }
                is_serving = (
                    row["campaign_status"] == "ENABLED"
                    and row["campaign_display"] == "RUNNING"
                    and row["ad_group_status"] == "ENABLED"
                    and row["ad_group_display"] == "RUNNING"
                )
                if is_serving:
                    serving.append(row)
                else:
                    active_not_serving.append(row)
    if read_errors and not args.allow_partial:
        raise CliError(
            f"Partial keyword live read: {len(read_errors)} campaign/ad-group/keyword reads failed or truncated; rerun with --allow-partial to inspect partial rows",
            "partial_read",
            details={
                "read_errors": read_errors,
                "pagination": pagination,
                "partial_serving_count": len(serving),
                "partial_active_not_serving_count": len(active_not_serving),
            },
        )
    rows = serving if args.serving_only else serving + active_not_serving
    return {
        "ok": True,
        "auth": auth,
        "partial": bool(read_errors),
        "pagination": pagination,
        "read_errors": read_errors,
        "serving_count": len(serving),
        "active_not_serving_count": len(active_not_serving),
        "rows": rows,
    }


def keyword_report_rows(client: Any, campaign_ids: list[int], start: date, end: date, nonzero_only: bool) -> list[dict[str, Any]]:
    from asa_api_client.models.reports import GranularityType

    rows: list[dict[str, Any]] = []
    for campaign_id in campaign_ids:
        report = model_dump(client.reports.keywords(campaign_id, start, end, granularity=GranularityType.DAILY))
        for row in report.get("row", []):
            total = row.get("total") or {}
            metadata = row.get("metadata") or {}
            spend = money_amount(total.get("local_spend"))
            impressions = total.get("impressions") or 0
            taps = total.get("taps") or 0
            installs = total.get("tap_installs") or 0
            if nonzero_only and impressions == 0 and taps == 0 and installs == 0 and spend == 0:
                continue
            bid = metadata.get("bid_amount") or {}
            rows.append(
                {
                    "campaign_id": campaign_id,
                    "campaign": metadata.get("campaign_name"),
                    "ad_group": metadata.get("ad_group_name"),
                    "keyword_id": metadata.get("keyword_id"),
                    "keyword": metadata.get("keyword"),
                    "match_type": metadata.get("match_type"),
                    "keyword_status": metadata.get("keyword_status"),
                    "bid": bid.get("amount") if isinstance(bid, dict) else bid,
                    "impr": impressions,
                    "taps": taps,
                    "installs": installs,
                    "new_downloads": total.get("tap_new_downloads") or 0,
                    "redownloads": total.get("tap_redownloads") or 0,
                    "spend": fmt_money(spend),
                    "cpi": cpi(spend, installs),
                    "ttr": total.get("ttr"),
                    "tap_install_rate": total.get("tap_install_rate"),
                }
            )
    return rows


def command_report_keywords(args: argparse.Namespace) -> dict[str, Any]:
    if args.latest_complete:
        if args.start or args.end:
            raise CliError("Use either --latest-complete or --start/--end, not both", "invalid_args")
        start = end = None
    else:
        if not args.start or not args.end:
            raise CliError("Provide both --start and --end, or use --latest-complete", "invalid_args")
        start = parse_date(args.start)
        end = parse_date(args.end)
        if end < start:
            raise CliError("--end must be on or after --start", "invalid_args")

    client, auth = client_from_args(args)
    if args.latest_complete:
        latest_day = None
        last_error = None
        for offset in range(1, args.lookback_days + 1):
            candidate = date.today() - timedelta(days=offset)
            try:
                rows = keyword_report_rows(client, args.campaign, candidate, candidate, args.nonzero_only)
                latest_day = candidate
                break
            except Exception as exc:
                last_error = str(exc)
        if latest_day is None:
            raise CliError(f"No complete report day found: {last_error}", "report_unavailable")
        start = end = latest_day
    else:
        rows = keyword_report_rows(client, args.campaign, start, end, args.nonzero_only)

    rows.sort(key=lambda row: (row.get("cpi") is None, Decimal(str(row.get("cpi") or "999999")), Decimal(str(row.get("spend") or "0")) * -1))
    return {"ok": True, "auth": auth, "start": start.isoformat(), "end": end.isoformat(), "rows": rows}


def command_keywords_set_bid(args: argparse.Namespace) -> dict[str, Any]:
    ensure_positive_money(args.bid, "bid")
    client, auth = client_from_args(args)
    before = read_bid_target(client, args.campaign, args.ad_group, args.keyword)
    target_currency = before.get("current_currency")
    if args.currency and target_currency and args.currency != target_currency and not args.force_currency:
        raise CliError(
            f"Requested currency {args.currency} does not match target currency {target_currency}; pass --force-currency to override",
            "currency_mismatch",
            details={"target": before, "requested_currency": args.currency},
        )
    if not args.currency and not target_currency:
        raise CliError("Could not determine target currency; pass --currency explicitly", "currency_required", details={"target": before})
    currency = args.currency or target_currency
    change = {
        "campaign_id": args.campaign,
        "campaign": before.get("campaign"),
        "ad_group_id": args.ad_group,
        "ad_group": before.get("ad_group"),
        "keyword_id": args.keyword,
        "keyword": before.get("keyword"),
        "match_type": before.get("match_type"),
        "keyword_status": before.get("keyword_status"),
        "current_bid": before.get("current_bid"),
        "current_currency": before.get("current_currency"),
        "new_bid": str(args.bid),
        "currency": currency,
        "currency_source": "flag" if args.currency else "target",
        "force_currency": args.force_currency,
    }
    if not args.apply:
        return {"ok": True, "dry_run": True, "auth": auth, "would_update": change, "verified_target": before, "apply_with": "--apply"}

    from asa_api_client.models import KeywordUpdate, Money

    result = (
        client.campaigns(args.campaign)
        .ad_groups(args.ad_group)
        .keywords.update_bulk([(args.keyword, KeywordUpdate(bid_amount=Money(amount=str(args.bid), currency=currency)))])
    )
    data = model_dump(result)
    after = read_bid_target(client, args.campaign, args.ad_group, args.keyword)
    verified = money_matches(after.get("current_bid"), args.bid)
    if not verified:
        raise CliError(
            "Bid update readback did not match requested bid",
            "verification_failed",
            details={"requested": change, "before": before, "updated": data.get("data", []), "after": after},
        )
    return {
        "ok": True,
        "dry_run": False,
        "auth": auth,
        "requested": change,
        "before": before,
        "updated": data.get("data", []),
        "after": after,
        "verified": verified,
    }


def command_request_get(args: argparse.Namespace) -> dict[str, Any]:
    path = clean_api_path(args.path)
    params = parse_query_params(args.param)
    client, auth = client_from_args(args)
    http_client = client._get_http_client()
    token = client._authenticator.get_access_token(http_client)
    url = f"{client._base_url.rstrip('/')}/{path}"
    response = http_client.request(
        "GET",
        url,
        params=params or None,
        headers={
            "Authorization": token.authorization_header,
            "X-AP-Context": f"orgId={client.org_id}",
            "Content-Type": "application/json",
        },
    )
    try:
        body: Any = response.json()
    except Exception:
        body = response.text

    if response.status_code >= 400:
        raise CliError(
            f"Apple Ads API GET failed with HTTP {response.status_code}",
            "apple_ads_request_failed",
            details={"method": "GET", "path": path, "status_code": response.status_code, "body": body},
        )

    return {
        "ok": True,
        "auth": auth,
        "method": "GET",
        "path": path,
        "params": params,
        "status_code": response.status_code,
        "body": body,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(prog="apple-ads", description="Composable Apple Ads CLI for operators and agents.")
    parser.add_argument("--json", action="store_true", help="Emit stable JSON to stdout.")
    parser.add_argument("--profile", help="Profile name from ~/.apple-ads/config.json.")
    parser.add_argument("--env-file", help="Apple Ads env file to load for this command.")
    parser.add_argument("--org", help="Apple Ads org ID override.")
    parser.add_argument("--version", action="version", version=f"apple-ads {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)

    doctor = subparsers.add_parser("doctor", help="Check config, auth variables, client import, and optional live reachability.")
    doctor.add_argument("--live", action="store_true", help="Run a live read-only API check.")
    doctor.add_argument("--reveal", action="store_true", help="Show full local profile IDs. Default masks account and app IDs.")
    doctor.set_defaults(func=command_doctor)

    profiles = subparsers.add_parser("profiles", help="Manage local non-secret profiles.")
    profile_sub = profiles.add_subparsers(dest="profile_command", required=True)
    profiles_list = profile_sub.add_parser("list", help="List configured profiles.")
    profiles_list.add_argument("--reveal", action="store_true", help="Show full local profile IDs. Default masks account and app IDs.")
    profiles_list.set_defaults(func=command_profiles_list)
    profiles_set = profile_sub.add_parser("set", help="Create or update a local non-secret profile.")
    profiles_set.add_argument("--name", required=True, help="Profile name.")
    profiles_set.add_argument("--org", help="Apple Ads org ID.")
    profiles_set.add_argument("--env-file", help="Path to an env file containing Apple Ads credentials.")
    profiles_set.add_argument("--adam-id", help="Optional app Adam ID for documentation and defaults.")
    profiles_set.add_argument("--default", action="store_true", help="Make this the default profile.")
    profiles_set.add_argument("--write", action="store_true", help="Write the profile. Default is dry-run.")
    profiles_set.set_defaults(func=command_profiles_set)

    campaigns = subparsers.add_parser("campaigns", help="Campaign commands.")
    campaign_sub = campaigns.add_subparsers(dest="campaign_command", required=True)
    campaigns_list = campaign_sub.add_parser("list", help="List campaigns.")
    campaigns_list.add_argument("--limit", type=parse_positive_int, default=1000, help="Page size per Apple Ads API request.")
    campaigns_list.add_argument("--max-pages", type=parse_positive_int, default=100, help="Maximum pages to fetch before treating the read as partial.")
    campaigns_list.add_argument("--allow-partial", action="store_true", help="Return partial rows instead of failing if the read is truncated.")
    campaigns_list.set_defaults(func=command_campaigns_list)

    ad_groups = subparsers.add_parser("ad-groups", help="Ad group commands.")
    ad_group_sub = ad_groups.add_subparsers(dest="ad_group_command", required=True)
    ad_groups_list = ad_group_sub.add_parser("list", help="List ad groups in a campaign.")
    ad_groups_list.add_argument("--campaign", required=True, type=parse_positive_int, help="Campaign ID.")
    ad_groups_list.add_argument("--limit", type=parse_positive_int, default=1000, help="Page size per Apple Ads API request.")
    ad_groups_list.add_argument("--max-pages", type=parse_positive_int, default=100, help="Maximum pages to fetch before treating the read as partial.")
    ad_groups_list.add_argument("--allow-partial", action="store_true", help="Return partial rows instead of failing if the read is truncated.")
    ad_groups_list.set_defaults(func=command_ad_groups_list)

    keywords = subparsers.add_parser("keywords", help="Keyword commands.")
    keyword_sub = keywords.add_subparsers(dest="keyword_command", required=True)
    keywords_list = keyword_sub.add_parser("list", help="List keywords in an ad group.")
    keywords_list.add_argument("--campaign", required=True, type=parse_positive_int, help="Campaign ID.")
    keywords_list.add_argument("--ad-group", required=True, type=parse_positive_int, help="Ad group ID.")
    keywords_list.add_argument("--limit", type=parse_positive_int, default=1000, help="Page size per Apple Ads API request.")
    keywords_list.add_argument("--max-pages", type=parse_positive_int, default=100, help="Maximum pages to fetch before treating the read as partial.")
    keywords_list.add_argument("--allow-partial", action="store_true", help="Return partial rows instead of failing if the read is truncated.")
    keywords_list.set_defaults(func=command_keywords_list)
    keywords_live = keyword_sub.add_parser("live", help="List active keywords and distinguish currently serving keywords.")
    keywords_live.add_argument("--limit", type=parse_positive_int, default=1000, help="Keyword page size per Apple Ads API request.")
    keywords_live.add_argument("--max-pages", type=parse_positive_int, default=100, help="Maximum pages per list call before treating the read as partial.")
    keywords_live.add_argument("--serving-only", action="store_true", help="Only show keywords in running campaign/ad-group pairs.")
    keywords_live.add_argument("--allow-partial", action="store_true", help="Return partial rows instead of failing if any ad group/keyword read fails.")
    keywords_live.set_defaults(func=command_keywords_live)
    set_bid = keyword_sub.add_parser("set-bid", help="Set a keyword bid. Dry-run unless --apply is present.")
    set_bid.add_argument("--campaign", required=True, type=parse_positive_int, help="Campaign ID.")
    set_bid.add_argument("--ad-group", required=True, type=parse_positive_int, help="Ad group ID.")
    set_bid.add_argument("--keyword", required=True, type=parse_positive_int, help="Keyword ID.")
    set_bid.add_argument("--bid", required=True, type=parse_positive_money, help="New bid amount.")
    set_bid.add_argument("--currency", help="Currency code. Defaults to the target keyword/ad group/campaign currency.")
    set_bid.add_argument("--force-currency", action="store_true", help="Allow an explicit --currency that differs from the live target currency.")
    set_bid.add_argument("--apply", action="store_true", help="Apply the live bid update.")
    set_bid.set_defaults(func=command_keywords_set_bid)

    reports = subparsers.add_parser("reports", help="Report commands.")
    report_sub = reports.add_subparsers(dest="report_command", required=True)
    report_keywords = report_sub.add_parser("keywords", help="Keyword performance report.")
    report_keywords.add_argument("--campaign", required=True, type=parse_positive_int, action="append", help="Campaign ID. Repeatable.")
    report_keywords.add_argument("--start", help="Start date YYYY-MM-DD.")
    report_keywords.add_argument("--end", help="End date YYYY-MM-DD.")
    report_keywords.add_argument("--latest-complete", action="store_true", help="Find latest complete single-day report.")
    report_keywords.add_argument("--lookback-days", type=parse_positive_int, default=7, help="Days to walk back for --latest-complete.")
    report_keywords.add_argument("--nonzero-only", action="store_true", help="Drop all-zero rows.")
    report_keywords.set_defaults(func=command_report_keywords)

    request = subparsers.add_parser("request", help="Raw read-only Apple Ads API request.")
    request_sub = request.add_subparsers(dest="request_command", required=True)
    request_get = request_sub.add_parser("get", help="Run a raw GET request relative to the configured Apple Ads API version.")
    request_get.add_argument("path", help="API path relative to the configured Apple Ads API version, for example campaigns.")
    request_get.add_argument("--param", action="append", help="Query parameter as key=value. Repeatable.")
    request_get.set_defaults(func=command_request_get)

    return parser


def normalize_json_flag(argv: list[str]) -> tuple[list[str], bool]:
    json_mode = "--json" in argv
    if json_mode:
        argv = [arg for arg in argv if arg != "--json"]
        argv.insert(0, "--json")
    return argv, json_mode


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    argv, json_mode = normalize_json_flag(argv)
    JsonArgumentParser.json_errors = json_mode
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload = args.func(args)
        emit(payload, args.json)
        return 0
    except CliError as exc:
        payload = {"ok": False, "error": {"code": exc.code, "message": str(exc)}}
        if exc.details:
            payload["details"] = exc.details
        if args.json:
            emit(payload, True)
        else:
            print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        payload = {"ok": False, "error": {"code": "unexpected_error", "message": str(exc)}}
        if args.json:
            emit(payload, True)
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
