# JSON contract

Use `--json` for agent and script workflows.

## Success

```json
{
  "ok": true,
  "rows": []
}
```

## Error

```json
{
  "ok": false,
  "error": {
    "code": "invalid_args",
    "message": "argument --campaign: must be a positive integer"
  }
}
```

## Pagination

Inventory commands return pagination metadata when the Apple Ads API exposes totals.

```json
{
  "ok": true,
  "partial": false,
  "pagination": {
    "total_results": 1001,
    "returned": 1001,
    "page_count": 2,
    "truncated": false
  },
  "rows": []
}
```

If `truncated` is true and `--allow-partial` was not passed, commands should fail with `partial_read`.

## Redaction

The CLI should not print credentials. Diagnostics should report whether credentials exist, not their values.

Local profile account and app IDs are masked by default. Use `--reveal` only for local debugging when exact IDs are needed.

## Raw read-only requests

`request get` returns the parsed response body under `body`:

```json
{
  "ok": true,
  "method": "GET",
  "path": "campaigns",
  "params": {
    "limit": "10"
  },
  "status_code": 200,
  "body": {}
}
```

The command accepts only relative paths and does not expose raw write methods.
