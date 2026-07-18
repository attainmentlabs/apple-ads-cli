# Architecture

Apple Ads CLI keeps strategy outside the binary. The CLI exposes safe primitives for account inventory, keyword reporting, and dry-run-first writes.

## Modules

- `apple_ads_cli.cli`: command parser and Apple Ads command implementations.
- `apple_ads_cli.errors`: stable CLI error type.
- `apple_ads_cli.pagination`: pagination, model dumping, and partial-read helpers.
- `apple_ads_cli.redaction`: output redaction helpers for local paths and profile IDs.

## Command design

Commands use product nouns first:

```bash
apple-ads --json campaigns list
apple-ads --json ad-groups list --campaign CAMPAIGN_ID
apple-ads --json keywords list --campaign CAMPAIGN_ID --ad-group AD_GROUP_ID
apple-ads --json reports keywords --campaign CAMPAIGN_ID --latest-complete
```

Live writes use narrow verbs and explicit apply flags:

```bash
apple-ads --json keywords set-bid --campaign CAMPAIGN_ID --ad-group AD_GROUP_ID --keyword KEYWORD_ID --bid 1.25
apple-ads --json keywords set-bid --campaign CAMPAIGN_ID --ad-group AD_GROUP_ID --keyword KEYWORD_ID --bid 1.25 --apply
```

## Raw request hatch

`request get` is read-only and accepts only relative Apple Ads API paths:

```bash
apple-ads --json request get campaigns --param limit=10
```

It is intended as a repair hatch when a high-level read command is missing.
