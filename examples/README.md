# Examples

These examples use placeholder IDs. Replace them with values from your Apple Ads account.

## 1. Check setup

```bash
apple-ads --json doctor
```

Use `--live` after credentials are configured:

```bash
apple-ads --json doctor --live
```

## 2. Configure a local profile

Preview:

```bash
apple-ads --json profiles set \
  --name demo \
  --env-file ~/.config/apple-ads/demo.env \
  --org 1234567890 \
  --default
```

Apply:

```bash
apple-ads --json profiles set \
  --name demo \
  --env-file ~/.config/apple-ads/demo.env \
  --org 1234567890 \
  --default \
  --write
```

## 3. Inventory campaigns and keywords

```bash
apple-ads --json campaigns list
apple-ads --json ad-groups list --campaign CAMPAIGN_ID
apple-ads --json keywords list --campaign CAMPAIGN_ID --ad-group AD_GROUP_ID
apple-ads --json keywords live --serving-only
```

## 4. Pull keyword report rows

```bash
apple-ads --json reports keywords \
  --campaign CAMPAIGN_ID \
  --latest-complete \
  --nonzero-only
```

## 5. Preview a bid update

```bash
apple-ads --json keywords set-bid \
  --campaign CAMPAIGN_ID \
  --ad-group AD_GROUP_ID \
  --keyword KEYWORD_ID \
  --bid 1.25
```

Apply only after reviewing the preview:

```bash
apple-ads --json keywords set-bid \
  --campaign CAMPAIGN_ID \
  --ad-group AD_GROUP_ID \
  --keyword KEYWORD_ID \
  --bid 1.25 \
  --apply
```

## 6. Use the raw read-only hatch

```bash
apple-ads --json request get campaigns --param limit=10
```

Use high-level commands first. Use `request get` only when a read-only Apple Ads API endpoint is missing from the CLI.
