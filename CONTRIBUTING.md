# Contributing

Thanks for helping improve Apple Ads CLI by Attainment.

## Local setup

```bash
python3 -m pip install -e .
make check
```

## Development rules

- Keep command output safe for copy and paste into issue threads, pull requests, and agent transcripts.
- Do not commit credentials, Apple Ads account IDs, app IDs, campaign IDs, ad group IDs, keyword IDs, or private local paths.
- Keep live write commands dry-run by default.
- Do not add broad mutation commands such as `fix`, `auto`, or `optimize`.
- Prefer narrow commands that read, preview, or update one explicit resource.
- Keep `--json` stable and machine-readable.
- Return nonzero for invalid input, auth failures, API errors, and partial reads that were not explicitly allowed.

## Pull request checklist

- [ ] `make check` passes.
- [ ] `python scripts/public_safety_scan.py` passes.
- [ ] README or examples were updated when command behavior changed.
- [ ] Any new live write path is dry-run first and has an explicit apply flag.
- [ ] New API reads expose pagination or state clearly why pagination is not relevant.
- [ ] Output does not print secrets or full local profile IDs by default.
