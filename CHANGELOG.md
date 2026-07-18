# Changelog

All notable changes to this project will be documented here.

## 0.1.0

Initial alpha release.

- Added `apple-ads` console command.
- Added `apple-ads --version`.
- Added credential-safe `doctor`.
- Added local non-secret profiles.
- Added campaign, ad group, and keyword inventory reads.
- Added paginated list handling with truncation metadata.
- Added live keyword inventory view.
- Added keyword performance reports.
- Added dry-run-first keyword bid updates with live readback verification.
- Added read-only `request get` escape hatch for Apple Ads API endpoints without high-level commands.
- Made local and CI checks run `doctor` against a clean temp home instead of a developer profile.
- Added public README, examples, CI, contribution guide, and security policy.
- Added issue templates, pull request template, Dependabot config, roadmap, install docs, architecture docs, and public safety scan.
- Split CLI support code into error, pagination, and redaction modules.
- Added repo-local Codex companion skill and release-process documentation.
