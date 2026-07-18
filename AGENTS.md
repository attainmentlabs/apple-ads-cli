# apple-ads-cli

Python CLI for Apple Ads account work. Public repo target: `attainmentlabs/apple-ads-cli`.

## What This Repo Is

Agent-friendly Apple Ads CLI. It wraps `asa-api-client` with stable JSON, paginated inventory reads, profile config, keyword reports, and dry-run-first keyword bid updates.

## Stack

- Python package via `pyproject.toml`
- `asa-api-client`
- Console command: `apple-ads`

## Rules

- No credentials, account IDs, app IDs, campaign IDs, ad group IDs, or keyword IDs in committed examples.
- No app-specific defaults in this public repo.
- Use placeholder IDs in docs.
- Keep write commands dry-run by default.
- Do not run `--apply` without explicit user approval for the exact live change.
- No em dashes or en dashes in code, comments, docs, or release text.
- `MEMORY.md` is local-only and gitignored.

## Checks

Run before commit:

```bash
python3 -m unittest discover -s tests
PYTHONPYCACHEPREFIX=/private/tmp/apple-ads-cli-pycache python3 -m compileall apple_ads_cli
HOME=/private/tmp/apple-ads-cli-check-home python3 -m apple_ads_cli.cli --json doctor
git diff --check
```

Also run a public-safety scan for app names, local user paths, credential-folder paths, real account IDs, real campaign IDs, real ad group IDs, real keyword IDs, and forbidden dash characters before any public push.

## Publishing

Use the Attainment GitHub org under the `marcusdavidc` account. Follow the parent Attainment GitHub rules. Do not push directly to `main` unless Marcus explicitly approves the initial public repository bootstrap.
