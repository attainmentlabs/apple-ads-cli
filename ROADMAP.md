# Roadmap

Apple Ads CLI is an alpha tool. The goal is a safe command layer for Apple Search Ads operators and agent workflows.

## Near term

- Add campaign budget preview and apply commands.
- Add ad group pause, enable, and budget commands.
- Add negative keyword list, create, and delete flows with dry-run previews.
- Add search term reports.
- Add campaign and ad group resolve commands for name-to-ID lookup.
- Add process-level tests for installed command behavior.

## Later

- Publish signed GitHub releases.
- Add PyPI release automation.
- Add richer examples for common Apple Search Ads optimization loops.
- Add optional CSV export for keyword and search-term reports.
- Add shell completion.

## Guardrails

- Keep live writes narrow and explicit.
- Keep dry-run previews as approval artifacts.
- Keep raw requests read-only unless a future version introduces a separately gated write path.
- Keep output safe for copy and paste into public issues.
